"""SeatRelay 업무 트랜잭션. 각 호출은 autocommit 연결에서 자체 경계를 연다."""
import json
import re
from psycopg.errors import UniqueViolation
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
SQL = json.loads(Path(__file__).with_name("queries.json").read_text(encoding="utf-8"))
PAGE_SIZE = 10
GENRES = ("뮤지컬","영화","콘서트","클래식","연극","무용","공연")


class RuleError(ValueError):
    pass


class SeatChanged(RuleError):
    """좌석 상태가 바뀌어 관객의 재확인이 필요하다."""


def query(conn, number, *args):
    return conn.execute(SQL[f"QRY-{number:02}"], args)


def create_performance(conn, title, starts_at, seat_codes, concert_id=None, genre="공연"):
    if concert_id is None and genre not in GENRES:
        raise RuleError("등록할 장르를 선택해 주세요.")
    if concert_id is not None and not 0 < concert_id < 2**63:
        raise RuleError("등록된 작품을 선택해 주세요.")
    if concert_id is None and not 1 <= len(title.strip()) <= 120:
        raise RuleError("공연명을 1~120자로 입력해 주세요.")
    if not 1 <= len(seat_codes) <= 500 or len(set(seat_codes)) != len(seat_codes):
        raise RuleError("서로 다른 좌석 코드를 1~500개 입력해 주세요.")
    if any(not re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]{2,3}", code) or len(code)>24 for code in seat_codes):
        raise RuleError("좌석 코드는 A-01처럼 입력해 주세요.")
    if starts_at <= datetime.now(KST):
        raise RuleError("시작 시각은 현재 이후로 지정해 주세요.")
    try:
        with conn.transaction():
            # 관리자끼리의 중복 개설을 방지한다. 관객 요청은 이 잠금을 쓰지 않는다.
            query(conn,21)
            if concert_id is None:
                row = query(conn,1,title.strip(),genre).fetchone()
                if row is None:
                    raise RuleError("같은 장르에 등록된 작품입니다. 작품 선택에서 기존 작품을 골라 주세요.")
                concert_id = row["concert_id"]
            pid = query(conn,2,concert_id,starts_at).fetchone()["performance_id"]
            query(conn,3,pid,seat_codes)
        return pid
    except UniqueViolation as exc:
        raise RuleError("같은 작품에 이미 등록된 시작 시각입니다.") from exc


def renew_catalog(conn, posters):
    works = [(genre,title) for genre,items in posters.items() for title in items]
    with conn.transaction():
        query(conn,21)
        result = query(conn,22,[g for g,_ in works],[t for _,t in works]).fetchone()
        if not result["shows"]:
            raise RuleError("남은 시연 회차가 있거나 등록된 기본 작품이 없습니다. 기존 내역을 유지합니다.")
        return result


def bounds(since, until):
    start = datetime.combine(since, time.min, KST) if since else "-infinity"
    end = (datetime.combine(until, time.min, KST) + timedelta(days=1)
           if until and until < until.max else "infinity")
    return start, end


def browse(conn, keyword, day, page, performance_id=None, *, kind="", overview=False, viewer=None):
    if performance_id is not None:
        return query(conn, 5, viewer, performance_id).fetchall()
    # 홈은 장르별 첫 열, 전체보기는 작품 단위로 페이지를 나눈다.
    limit = None if overview else PAGE_SIZE
    return query(conn, 4, *bounds(day, day), keyword, kind, kind, not overview,
                 PAGE_SIZE, limit, (page-1)*PAGE_SIZE).fetchall()


def lock_show(conn, pid):
    if not query(conn, 6, pid).fetchone():
        raise RuleError("회차를 찾을 수 없습니다.")
    if not query(conn,23,pid).fetchone()["open"]:
        raise RuleError("이미 시작된 회차입니다.")


def is_booked(conn, pid, code):
    row = query(conn, 8, pid, code).fetchone()
    if row is None:
        raise RuleError("존재하지 않는 좌석입니다.")
    return row["booking_id"] is not None


def check_new(conn, uid, pid, code, waiting):
    lock_show(conn, pid)
    if query(conn, 7, pid, uid, pid, uid).fetchone()["active"]:
        raise RuleError("이 회차에 이미 예매 또는 대기가 있습니다.")
    occupied = is_booked(conn, pid, code)
    if waiting and not occupied:
        raise SeatChanged("선택한 좌석이 비었어요. 좌석을 확인하고 직접 예매해 주세요.")
    if not waiting and occupied:
        raise SeatChanged("이미 예매된 좌석입니다. 취소표 대기를 신청하거나 다른 좌석을 선택해 주세요.")


def book_seat(conn, user_id, performance_id, seat_code):
    with conn.transaction():
        check_new(conn,user_id,performance_id,seat_code,False)
        return query(conn,9,performance_id,seat_code,user_id,"DIRECT").fetchone()["booking_id"]


def join_queue(conn, user_id, performance_id, seat_code):
    with conn.transaction():
        check_new(conn,user_id,performance_id,seat_code,True)
        return query(conn,10,performance_id,seat_code,user_id).fetchone()["wait_id"]


def change_wait(conn, user_id, performance_id, wait_id, target=None):
    with conn.transaction():
        lock_show(conn,performance_id)
        old = query(conn,11,performance_id,wait_id,user_id).fetchone()
        if not old:
            raise RuleError("변경 가능한 본인의 대기가 없습니다.")
        if target is None:
            return None
        if target == old["seat_code"] or not is_booked(conn,performance_id,target):
            raise RuleError("다른 예매 완료 좌석을 선택해 주세요. 기존 대기는 유지됩니다.")
        return query(conn,10,performance_id,target,user_id).fetchone()["wait_id"]


def cancel_booking(conn, user_id, performance_id, booking_id):
    with conn.transaction():
        lock_show(conn,performance_id)
        old = query(conn,12,performance_id,booking_id,user_id).fetchone()
        if not old:
            raise RuleError("취소 가능한 본인의 예매가 없습니다.")
        code = old["seat_code"]
        first = query(conn,13,performance_id,code).fetchone()
        if first:
            query(conn,14,first["wait_id"])
            query(conn,9,performance_id,code,first["user_id"],"WAITLIST")
        return bool(first)


def my_activity(conn, user_id, *, include_targets=False):
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        bookings = query(conn,16,user_id).fetchall()
        waits = query(conn,15,user_id).fetchall()
        if not include_targets:
            return bookings, waits
        targets = {}
        for row in query(conn,24,user_id):
            targets.setdefault(row["performance_id"], []).append(row["seat_code"])
        return bookings, waits, targets


def pending_assignments(conn, uid):
    return query(conn, 19, uid).fetchall()


def acknowledge_assignments(conn, uid, booking_ids):
    # 이번 팝업에서 본 예매만 처리한다. 팝업이 열린 사이 배정된 좌석은 다음 알림에 남긴다.
    with conn.transaction():
        return query(conn, 20, uid, booking_ids).fetchall()


def performance_stats(conn, since=None, until=None, kind=""):
    return query(conn, 17, *bounds(since, until), kind, kind).fetchall()


def reports(conn, since=None, until=None, kind=""):
    # 두 표는 같은 시점의 예약 건수를 사용한다.
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        rows = performance_stats(conn, since, until, kind)
        groups = query(conn, 18, *bounds(since, until), kind, kind).fetchall()
    return rows, groups
