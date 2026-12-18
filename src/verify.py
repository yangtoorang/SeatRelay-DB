"""실행: python src/run.py --verify. 별도 임시 스키마에 한해 생성/검증/정리."""
import os
import secrets
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
import service as s

ROOT = Path(__file__).resolve().parent
SQL_DIR = ROOT.parent / "sql"
DSN = os.environ["DATABASE_URL"]
SCHEMA = "sr_test_" + uuid.uuid4().hex
os.environ.setdefault("SECRET_KEY", secrets.token_hex(32))
from app import app


def connect():
    return psycopg.connect(DSN, autocommit=True,row_factory=dict_row,
                           options=f"-csearch_path={SCHEMA} -cTimeZone=Asia/Seoul")


class Verification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner = psycopg.connect(DSN,autocommit=True)
        cls.owner.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(SCHEMA)))
        cls.addClassCleanup(cls.cleanup)

    @classmethod
    def cleanup(cls):
        cls.owner.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(SCHEMA)))
        cls.owner.close()

    def setUp(self):
        self.c = connect()
        self.addCleanup(self.c.close)
        with self.c.transaction():
            for t in ("wait_entry","booking","seat","performance","concert","app_user"):
                self.c.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(t)))
            for filename in ("schema.sql","seed.sql"):
                self.c.execute((SQL_DIR / filename).read_text(encoding="utf8"))
        self.pid = self.c.execute("SELECT performance_id FROM performance").fetchone()["performance_id"]
        self.a,self.b,self.d,self.e = [r["user_id"] for r in self.c.execute(
            "SELECT user_id FROM app_user WHERE role='VIEWER' ORDER BY login_name")]
        self.one = "A-01"
        self.two = "A-02"

    def booked(self,uid,code):
        return s.book_seat(self.c,uid,self.pid,code)

    def wait(self,uid,code):
        return s.join_queue(self.c,uid,self.pid,code)

    def test_01_setup_search_reserve(self):
        start=datetime.now(s.KST)+timedelta(days=4)
        pid=s.create_performance(self.c,"재즈 공연",start,[self.one,self.two])
        self.assertEqual(s.browse(self.c,"재즈",start.date(),1)[0]["performance_id"],pid)
        s.book_seat(self.c,self.a,pid,self.one)
        seats=s.browse(self.c,"",None,1,pid)
        self.assertEqual([i["available"] for i in seats],[False,True])
        stats=next(x for x in s.performance_stats(self.c) if x["performance_id"]==pid)
        self.assertEqual((stats["booked"],stats["waiting"]),(1,0))
        print("TEST-01  A-01 예매 / A-02 빈자리 / 확정 1건 / 대기 0건")

    def race(self, jobs):
        barrier=threading.Barrier(len(jobs))
        def worker(job):
            with connect() as c:
                barrier.wait(timeout=6)
                try:
                    job(c)
                    return True
                except s.RuleError:
                    return False
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            return list(pool.map(worker,jobs))

    def test_02_two_connections_one_seat(self):
        result=self.race([lambda c:s.book_seat(c,self.a,self.pid,self.one),
                          lambda c:s.book_seat(c,self.b,self.pid,self.one)])
        self.assertEqual(sorted(result),[False,True])
        self.assertEqual(s.performance_stats(self.c)[0]["booked"],1)
        n=self.c.execute("SELECT count(*) AS n FROM booking WHERE performance_id=%s AND seat_code=%s AND cancelled_at IS NULL",(self.pid,self.one)).fetchone()["n"]
        self.assertEqual(n,1)
        print(f"TEST-02  요청 2건 / 성공 {sum(result)}건 / 거절 {result.count(False)}건 / A-01 유효 예매 {n}건")

    def fifo_setup(self):
        booking=self.booked(self.a,self.one)
        self.wait(self.b,self.one)
        self.wait(self.d,self.one)
        return booking

    def test_03_fifo_assignment(self):
        bid=self.fifo_setup()
        self.assertTrue(s.cancel_booking(self.c,self.a,self.pid,bid))
        b,w=s.my_activity(self.c,self.b)
        self.assertEqual((b[0]["source"],w[0]["state"]),("WAITLIST","ASSIGNED"))
        self.assertEqual(s.my_activity(self.c,self.d)[1][0]["pos"],1)
        stats=s.performance_stats(self.c)[0]
        self.assertEqual((stats["booked"],stats["waiting"]),(1,1))
        print("TEST-03  A 취소 / B 자동 배정 / C 대기 1번 / 확정 1건 / 대기 1건")
        with self.assertRaises(s.RuleError):
            s.cancel_booking(self.c,self.a,self.pid,bid)

    def test_04_database_failure_rolls_back(self):
        bid=self.fifo_setup()
        self.c.execute("""ALTER TABLE booking ADD CONSTRAINT demo_failure CHECK(source <> 'WAITLIST')""")
        with self.assertRaises(psycopg.errors.CheckViolation):
            s.cancel_booking(self.c,self.a,self.pid,bid)
        with connect() as independent:
            self.assertIsNone(s.my_activity(independent,self.a)[0][0]["cancelled_at"])
            for uid,pos in [(self.b,1),(self.d,2)]:
                bookings,waits=s.my_activity(independent,uid)
                self.assertEqual((bookings,waits[0]["state"],waits[0]["pos"]),([],"WAITING",pos))
        self.c.execute("ALTER TABLE booking DROP CONSTRAINT demo_failure")
        print("TEST-04  CHECK 위반 후 롤백 / A 예매 유지 / B 1번 / C 2번")
        self.assertTrue(s.cancel_booking(self.c,self.a,self.pid,bid))

    def test_05_move_and_withdraw(self):
        self.booked(self.a,self.one)
        self.booked(self.e,self.two)
        wid=self.wait(self.b,self.one)
        self.wait(self.d,self.two)
        new=s.change_wait(self.c,self.b,self.pid,wid,self.two)
        self.assertEqual(s.my_activity(self.c,self.b)[1][0]["pos"],2)
        s.change_wait(self.c,self.b,self.pid,new)
        self.assertEqual(s.my_activity(self.c,self.b)[1][0]["state"],"CANCELLED")
        self.assertEqual(s.my_activity(self.c,self.d)[1][0]["pos"],1)

    def test_06_race_booking_and_wait_by_same_user(self):
        self.booked(self.e,self.two)
        result=self.race([lambda c:s.book_seat(c,self.b,self.pid,self.one),
                          lambda c:s.join_queue(c,self.b,self.pid,self.two)])
        self.assertEqual(sorted(result),[False,True])
        b,w=s.my_activity(self.c,self.b)
        self.assertEqual(len(b)+len(w),1)
        print(f"TEST-06  동일 사용자의 예매와 대기 동시 요청 / 성공 {sum(result)}건 / 유효 예매 {len(b)}건 / 대기 {len(w)}건")

    def test_07_empty_queue_reopens(self):
        bid=self.booked(self.a,self.one)
        self.assertFalse(s.cancel_booking(self.c,self.a,self.pid,bid))
        self.assertTrue(s.browse(self.c,"",None,1,self.pid)[0]["available"])

    def test_08_failed_move_preserves_position(self):
        self.booked(self.a,self.one)
        wid=self.wait(self.b,self.one)
        for code in (self.one,self.two,"Z-99"):
            with self.assertRaises(s.RuleError):
                s.change_wait(self.c,self.b,self.pid,wid,code)
        self.assertEqual(s.my_activity(self.c,self.b)[1][0]["pos"],1)

    def test_09_ownership_constraints(self):
        bid=self.booked(self.a,self.one)
        with self.assertRaises(s.RuleError):
            s.cancel_booking(self.c,self.b,self.pid,bid)
        with self.assertRaises(psycopg.errors.UniqueViolation):
            s.query(self.c,9,self.pid,self.one,self.b,"DIRECT")
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            s.query(self.c,9,self.pid,"Z-00",self.b,"DIRECT")
        with self.assertRaises(psycopg.errors.CheckViolation):
            s.query(self.c,9,self.pid,self.two,self.b,"INVALID")

    def test_10_http_roles_and_account_flows(self):
        from flask import g
        def testdb():
            if 'conn' not in g:
                g.conn=connect()
            return g.conn
        with patch("app.db",testdb):
            client=app.test_client()
            def login(name):
                client.get("/login")
                with client.session_transaction() as session:
                    token=session["csrf"]
                self.assertEqual(client.post("/login",data=dict(login=name,password="SeatRelay-demo!",csrf=token)).status_code,302)
                with client.session_transaction() as session:
                    return session["csrf"]
            token=login("guest_a")
            self.assertEqual(client.get("/admin").status_code,403)
            url=f"/shows/{self.pid}"
            self.assertIn(b"A-01",client.get(url).data)
            self.assertEqual(client.post(url+"/book",data=dict(seat=self.one)).status_code,400)
            history=client.post(url+"/book",data=dict(seat=self.one,csrf=token),follow_redirects=True)
            self.assertIn("예매 확정".encode(),history.data)
            client.post("/logout",data=dict(csrf=token))
            token=login("guest_b")
            response=client.post(url+"/wait",data=dict(seat=self.one,csrf=token,agree="yes"),follow_redirects=True)
            self.assertIn("현재 1번".encode(),response.data)
            client.post("/logout",data=dict(csrf=token))
            login("admin")
            self.assertEqual(client.get("/admin").status_code,200)
            self.assertEqual(client.get("/mine").status_code,403)

    def test_11_fifo_index_plans(self):
        self.booked(self.a,self.one)
        self.c.execute("""INSERT INTO wait_entry(user_id,performance_id,seat_code,state)
            SELECT %s,%s,'A-01','CANCELLED' FROM generate_series(1,10000)""",(self.b,self.pid))
        self.booked(self.e,self.two)
        self.c.execute("""WITH audience AS (
            INSERT INTO app_user(login_name,password_hash,role)
            SELECT 'bench_'||n,'disabled','VIEWER' FROM generate_series(1,2000) AS n
            RETURNING user_id)
            INSERT INTO wait_entry(user_id,performance_id,seat_code,state)
            SELECT user_id,%s,'A-02','WAITING' FROM audience""",(self.pid,))
        self.wait(self.b,self.one)
        self.c.execute("ANALYZE wait_entry")
        def plan():
            statement="EXPLAIN (ANALYZE, BUFFERS) "+s.SQL["QRY-13"]
            return "\n".join(x["QUERY PLAN"] for x in self.c.execute(statement,(self.pid,self.one)))
        self.c.execute("DROP INDEX ix_wait_fifo")
        before=plan()
        self.c.execute("CREATE INDEX ix_wait_fifo ON wait_entry(performance_id,seat_code,wait_id) WHERE state='WAITING'")
        after=plan()
        print("\nPostgreSQL",self.c.info.server_version,"/ rows 12001 / QRY-13\n[Before]\n"+before+"\n[After]\n"+after)
        self.assertEqual(s.query(self.c,13,self.pid,self.one).fetchone()["user_id"],self.b)

    def test_12_interrupted_connection(self):
        bid=self.fifo_setup()
        interrupted=connect()
        try:
            interrupted.execute("BEGIN")
            s.query(interrupted,6,self.pid)
            s.query(interrupted,12,self.pid,bid,self.a)
            first=s.query(interrupted,13,self.pid,self.one).fetchone()
            s.query(interrupted,14,first["wait_id"])
        finally:
            interrupted.close()
        with connect() as independent:
            self.assertIsNone(s.my_activity(independent,self.a)[0][0]["cancelled_at"])
            self.assertEqual(s.my_activity(independent,self.b)[1][0]["pos"],1)
            self.assertEqual(s.my_activity(independent,self.d)[1][0]["pos"],2)
        print("TEST-12  커밋 전 연결 종료 / 독립 연결에서 A 예매, B 1번, C 2번 확인")

    def test_13_duplicate_and_bad_admin_input(self):
        starts=datetime.now(s.KST)+timedelta(days=1)
        for codes in ([],["A-01","A-01"],["invalid"]):
            with self.assertRaises(s.RuleError):
                s.create_performance(self.c,"잘못된 공연",starts,codes)
        self.assertEqual(len(s.browse(self.c,"잘못된 공연",None,1)),0)
        print("TEST-13  빈 목록, 중복 A-01, 잘못된 형식 거절 / 잘못된 공연 0건")
        self.booked(self.a,self.one)
        self.booked(self.e,self.two)
        with self.assertRaises(s.RuleError):
            self.wait(self.a,self.two)
        self.assertEqual(s.my_activity(self.c,self.a)[1],[])


    def test_14_pages_and_genres(self):
        start=datetime.now(s.KST)+timedelta(days=2)
        for i in range(12):
            pid=s.create_performance(self.c,f"영화제 {i}",start,[self.one],genre="영화")
        cid=self.c.execute("SELECT concert_id FROM performance WHERE performance_id=%s",(pid,)).fetchone()["concert_id"]
        s.create_performance(self.c,"",start+timedelta(days=1),[self.one],cid)
        s.create_performance(self.c,"영화제 1",start,[self.one],genre="연극")
        rows=lambda n:s.browse(self.c,"영화제",None,n,kind="영화")
        a,b=rows(1),rows(2)
        self.assertEqual((len(a),len(b),len(rows(3))),(10,2,0))
        self.assertEqual(len({r["concert_id"] for r in a+b}),12)
        self.assertEqual(sum(r["show_count"] for r in a+b),13)
        self.assertEqual(len(s.browse(self.c,"영화제",start.date(),1,kind="연극")),1)
        self.assertFalse(s.browse(self.c,"%",None,1))
        with self.assertRaises(s.RuleError):
            s.create_performance(self.c,"장르 오류",start,[self.one],genre="unknown")

    def test_15_report_counts_and_rate(self):
        start=datetime.now(s.KST)+timedelta(days=2)
        pid=s.create_performance(self.c,"테스트",start,[self.one,self.two],genre="영화")
        s.create_performance(self.c,"테스트2",start,[self.one],genre="영화")
        bid=s.book_seat(self.c,self.a,pid,self.one)
        for uid in [self.b,self.d]:
            s.join_queue(self.c,uid,pid,self.one)
        def report():
            return s.reports(self.c,start.date(),start.date(),"영화")
        rows,groups=report()
        self.assertEqual((rows[0]["capacity"],rows[0]["booked"],rows[0]["remaining"],rows[0]["waiting"]),(2,1,1,2))
        self.assertEqual(rows[0]["rate"],50)
        self.assertEqual(str(groups[0]["rate"]),"33.3")
        s.cancel_booking(self.c,self.a,pid,bid)
        self.assertEqual(report()[1][0]["waiting"],1)
        self.assertEqual(report()[1][0]["booked"],1)
        self.assertEqual(s.reports(self.c,until=start.date()-timedelta(days=1),kind="영화"),([],[]))
        cancel=self.booked(self.a,self.one)
        s.cancel_booking(self.c,self.a,self.pid,cancel)
        self.assertEqual(next(r for r in s.performance_stats(self.c) if r["performance_id"]==self.pid)["rate"],0)

    def test_16_catalog_and_migration(self):
        self.c.execute("ALTER TABLE concert DROP COLUMN genre")
        self.c.execute("INSERT INTO concert(title) VALUES ('[영화] 폭설'), ('[연극] 같은 제목')")
        for _ in range(2):
            with self.c.transaction():
                for name in ("migrate_genre.sql","catalog.sql"):
                    self.c.execute((SQL_DIR / name).read_text(encoding="utf8"))
        self.assertEqual(self.c.execute("SELECT count(*) AS n FROM concert").fetchone()["n"],50)
        self.assertEqual(self.c.execute("SELECT genre FROM concert WHERE title='폭설'").fetchone()["genre"],"영화")
        self.assertEqual(self.c.execute("SELECT genre FROM concert WHERE title='겨울 소극장 라이브'").fetchone()["genre"],"콘서트")
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.c.execute("INSERT INTO concert(title,genre) VALUES ('실패','unknown')")



    def test_17_assignment_once_per_owner(self):
        # 대기 2번이 1번으로 올라가거나 직접 예매한 경우에는 알림이 없다.
        bid = self.fifo_setup()
        self.assertFalse(s.pending_assignments(self.c,self.a))
        self.assertFalse(s.pending_assignments(self.c,self.b))
        s.cancel_booking(self.c,self.a,self.pid,bid)
        notice = s.pending_assignments(self.c,self.b)
        self.assertEqual([(r["seat_code"],r["title"]) for r in notice],
                         [(self.one,"겨울 소극장 라이브")])
        key = notice[0]["booking_id"]
        self.assertFalse(s.pending_assignments(self.c,self.d))
        self.assertFalse(s.acknowledge_assignments(self.c,self.d,[key]))
        self.assertEqual(s.pending_assignments(self.c,self.b),notice)
        self.assertEqual(len(s.acknowledge_assignments(self.c,self.b,[key])),1)
        self.assertFalse(s.acknowledge_assignments(self.c,self.b,[key]))
        self.assertFalse(s.pending_assignments(self.c,self.b))
        s.cancel_booking(self.c,self.b,self.pid,key)
        self.assertEqual(len(s.pending_assignments(self.c,self.d)),1)

    def test_18_unread_and_stale_assignments(self):
        first = self.fifo_setup()
        s.cancel_booking(self.c,self.a,self.pid,first)
        shown = s.pending_assignments(self.c,self.b)[0]["booking_id"]
        upcoming = datetime.now(s.KST)+timedelta(days=1)
        pid = s.create_performance(self.c,"두 번째 공연",upcoming,[self.one])
        second = s.book_seat(self.c,self.a,pid,self.one)
        s.join_queue(self.c,self.b,pid,self.one)
        s.cancel_booking(self.c,self.a,pid,second)
        notices = s.pending_assignments(self.c,self.b)
        self.assertEqual(len(notices),2)
        s.acknowledge_assignments(self.c,self.b,[shown])
        self.assertEqual([n["title"] for n in s.pending_assignments(self.c,self.b)],["두 번째 공연"])
        s.cancel_booking(self.c,self.b,self.pid,shown)
        self.c.execute("UPDATE performance SET starts_at=now()-interval '1 day' WHERE performance_id=%s",(pid,))
        self.assertFalse(s.pending_assignments(self.c,self.b))
        self.assertTrue(s.pending_assignments(self.c,self.d))
        last = s.pending_assignments(self.c,self.d)[0]["booking_id"]
        s.cancel_booking(self.c,self.d,self.pid,last)
        self.assertFalse(s.pending_assignments(self.c,self.d))

    def test_19_popup_login_and_read_receipt(self):
        from flask import g
        def testdb():
            if "conn" not in g:
                g.conn = connect()
            return g.conn
        def login(name):
            client=app.test_client()
            client.get("/login")
            with client.session_transaction() as sess:
                token=sess["csrf"]
            result=client.post("/login",data=dict(login=name,password="SeatRelay-demo!",csrf=token),
                               follow_redirects=True)
            self.assertEqual(result.status_code,200)
            with client.session_transaction() as sess:
                return client,result.data,sess["csrf"]
        with patch("app.db",testdb):
            bid=self.fifo_setup()
            s.cancel_booking(self.c,self.a,self.pid,bid)
            key=s.pending_assignments(self.c,self.b)[0]["booking_id"]
            marker=b'id="assignment-dialog"'
            client,data,token=login("guest_b")
            self.assertIn(marker,data)
            self.assertIn(self.one.encode(),data)
            self.assertEqual(client.post("/assignments/seen",data=dict(booking_id=key)).status_code,400)
            self.assertEqual(client.post("/assignments/seen",data=dict(booking_id="oops",csrf=token)).status_code,400)
            other,html,csrf=login("guest_c")
            self.assertNotIn(marker,html)
            other.post("/assignments/seen",data=dict(booking_id=key,csrf=csrf))
            self.assertIn(marker,client.get("/mine").data)
            ack=client.post("/assignments/seen",headers={"X-SeatRelay":"dialog"},
                            data=dict(booking_id=key,csrf=token))
            self.assertEqual(ack.status_code,204)
            self.assertNotIn(marker,client.get("/mine").data)
            self.assertNotIn(marker,login("guest_b")[1])

    def test_20_notification_upgrade(self):
        bid=self.fifo_setup()
        s.cancel_booking(self.c,self.a,self.pid,bid)
        self.c.execute("ALTER TABLE booking DROP COLUMN assignment_seen_at")
        migration=(SQL_DIR / "migrate_notifications.sql").read_text(encoding="utf-8")
        self.c.execute(migration)
        notices=s.pending_assignments(self.c,self.b)
        self.assertEqual(len(notices),1)
        s.acknowledge_assignments(self.c,self.b,[notices[0]["booking_id"]])
        self.c.execute(migration)
        self.assertFalse(s.pending_assignments(self.c,self.b))
        self.assertEqual(s.my_activity(self.c,self.d)[1][0]["pos"],1)


    def test_21_live_seat_status(self):
        bid = self.fifo_setup()
        def first(user):
            return s.browse(self.c,"",None,1,self.pid,viewer=user)[0]
        owner = first(self.a)
        self.assertEqual((owner["mine"],owner["waiting"],owner["my_pos"]),(True,2,None))
        self.assertEqual(first(self.b)["my_pos"],1)
        self.assertEqual(first(self.d)["my_pos"],2)
        public = first(None)
        self.assertEqual((public["mine"],public["waiting"],public["my_pos"]),(False,2,None))
        self.assertNotIn("user_id",public)
        s.cancel_booking(self.c,self.a,self.pid,bid)
        self.assertTrue(first(self.b)["mine"])
        self.assertEqual(first(self.d)["my_pos"],1)

    def test_22_expired_waits(self):
        self.fifo_setup()
        self.c.execute("UPDATE performance SET starts_at=CURRENT_TIMESTAMP-interval '1 hour'")
        stats,groups=s.reports(self.c)
        self.assertEqual((stats[0]["waiting"],groups[0]["waiting"]), (0,0))
        self.assertEqual(stats[0]["booked"],1)
        with self.assertRaises(s.RuleError):
            self.booked(self.e,self.two)
        self.assertEqual(len(s.my_activity(self.c,self.b)[1]),1)

    def test_23_catalog_duplicates(self):
        start=datetime.now(s.KST)+timedelta(days=1)
        pid=s.create_performance(self.c,"Relay",start,[self.one],genre="영화")
        cid=self.c.execute("SELECT concert_id FROM performance WHERE performance_id=%s",(pid,)).fetchone()["concert_id"]
        with self.assertRaises(s.RuleError):
            s.create_performance(self.c," relay ",start,[self.one],genre="영화")
        with self.assertRaises(s.RuleError):
            s.create_performance(self.c,"",start,[self.one],cid)
        s.create_performance(self.c,"",start+timedelta(hours=2),[self.one],cid)
        s.create_performance(self.c,"Relay",start,[self.one],genre="연극")
        self.assertEqual(sorted(r["show_count"] for r in s.browse(self.c,"Relay",None,1)),[1,2])

    def client_for(self,uid):
        from flask import g
        def testdb():
            if "conn" not in g:
                g.conn=connect()
            return g.conn
        stub=patch("app.db",testdb)
        stub.start()
        self.addCleanup(stub.stop)
        client=app.test_client()
        with client.session_transaction() as session:
            session.update(uid=uid,csrf="demo")
        return client

    def test_24_conflict_requires_consent(self):
        client=self.client_for(self.b)
        url=f"/shows/{self.pid}"
        self.assertEqual(client.get(url).status_code,200)
        self.booked(self.a,self.one)
        r=client.post(url+"/book",data=dict(csrf="demo",seat=self.one))
        self.assertEqual((r.status_code,r.location),(303,url+"?seat=A-01"))
        self.assertIn("이미 예매된 좌석".encode(),client.get(r.location).data)
        self.assertEqual(client.post(url+"/wait",data=dict(csrf="demo",seat=self.one)).status_code,400)
        self.assertEqual(s.my_activity(self.c,self.b),([],[]))
        self.assertEqual(client.post(url+"/wait",data=dict(csrf="demo",seat=self.one,agree="yes")).status_code,303)
        self.assertEqual(s.my_activity(self.c,self.b)[1][0]["pos"],1)

    def test_25_live_assignment_check(self):
        client=self.client_for(self.b)
        bid=self.fifo_setup()
        url="/assignments/pending"
        headers={"X-SeatRelay-Session":"demo"}
        self.assertEqual(client.get(url,headers=headers).status_code,204)
        s.cancel_booking(self.c,self.a,self.pid,bid)
        self.assertEqual(client.get(url,headers={"X-SeatRelay-Session":"old"}).status_code,401)
        r=client.get(url,headers=headers)
        self.assertEqual(r.status_code,200)
        self.assertIn(b'A-01',r.data)
        self.assertIn("no-store",r.headers["Cache-Control"])
        key=s.pending_assignments(self.c,self.b)[0]["booking_id"]
        client.post("/assignments/seen",data={"csrf":"demo","booking_id":key})
        self.assertEqual(client.get(url,headers=headers).status_code,204)

    def test_26_catalog_renewal(self):
        from app import POSTERS
        with self.c.transaction():
            self.c.execute((SQL_DIR / "catalog.sql").read_text(encoding="utf8"))
        with self.assertRaises(s.RuleError):
            s.renew_catalog(self.c,POSTERS)
        self.booked(self.a,self.one)
        self.c.execute("UPDATE performance SET starts_at=starts_at-interval '30 days'")
        self.assertEqual(s.renew_catalog(self.c,POSTERS),{"shows":48,"seats":2304})
        with self.assertRaises(s.RuleError):
            s.renew_catalog(self.c,POSTERS)
        self.assertEqual(self.c.execute("SELECT count(*) AS n FROM performance").fetchone()["n"],193)
        self.assertEqual(len(s.my_activity(self.c,self.a)[0]),1)

    def test_27_assignment_history_stats(self):
        bid=self.fifo_setup()
        s.cancel_booking(self.c,self.a,self.pid,bid)
        stats,groups=s.reports(self.c)
        row=stats[0]
        self.assertEqual((row["issued"],row["cancelled"],row["assigned"]),(2,1,1))
        self.assertEqual((row["booked"],groups[0]["waiting"]),(1,1))

    def test_28_move_targets(self):
        self.fifo_setup()
        self.booked(self.e,self.two)
        targets=s.my_activity(self.c,self.b,include_targets=True)[2]
        self.assertEqual(targets,{self.pid:[self.two]})
        self.assertEqual(s.my_activity(self.c,self.a,include_targets=True)[2],{})

    def test_29_registration_race(self):
        start=datetime.now(s.KST)+timedelta(days=3)
        def register(c):
            return s.create_performance(c,"동시 개설",start,[self.one],genre="클래식")
        result=self.race([register,register])
        self.assertEqual(sorted(result),[False,True])
        rows=s.browse(self.c,"동시 개설",None,1)
        self.assertEqual((len(rows),rows[0]["show_count"]),(1,1))
        print("TEST-29  관리자 요청 2건 / 작품 1개 / 회차 1개")

    def test_30_simultaneous_cancel(self):
        bid=self.fifo_setup()
        def cancel(c):
            return s.cancel_booking(c,self.a,self.pid,bid)
        self.assertEqual(sorted(self.race([cancel,cancel])),[False,True])
        self.assertEqual(len(s.pending_assignments(self.c,self.b)),1)
        self.assertEqual(s.my_activity(self.c,self.d)[1][0]["pos"],1)
        stats=s.performance_stats(self.c)[0]
        self.assertEqual((stats["assigned"],stats["booked"],stats["waiting"]),(1,1,1))
        print("TEST-30  중복 취소 요청 2건 / 자동 배정 1건 / C 대기 1번")


if __name__=="__main__":
    unittest.main(verbosity=2)

