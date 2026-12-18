import os
import hashlib
import json
from pathlib import Path
import hmac
import secrets
from datetime import date, datetime
from functools import wraps
from itertools import groupby
from threading import BoundedSemaphore

import psycopg
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash
import service as svc
from films import FILMS

ROOT = Path(__file__).resolve().parent
POSTERS = json.loads((ROOT / "posters.json").read_text(encoding="utf8"))
def verified_files():
    manifest = json.loads((ROOT / "poster_checksums.json").read_text(encoding="utf8"))
    verified = set()
    for filename, expected in manifest.items():
        try:
            content=(ROOT / "static/posters" / filename).read_bytes()
        except OSError:
            continue
        if hashlib.sha256(content).hexdigest()==expected:
            verified.add(filename)
    return verified

VERIFIED = verified_files()
KINDS = svc.GENRES
app = Flask(__name__)
app.config["SESSION_COOKIE_NAME"] = "seatrelay_v4_art"
app.config["TEMPLATES_AUTO_RELOAD"] = True
# 단일 프로세스에서 동시에 여는 요청별 연결을 제한한다. 유휴 연결은 두지 않는다.
db_slots = BoundedSemaphore(4)

@app.template_global()
def poster(kind, title):
    src = POSTERS.get(kind, {}).get(title)
    if kind=="영화" and title in FILMS:
        src=FILMS[title]["poster"]
    if not src:
        return ""
    name=src.rsplit("/",1)[1]
    if name in VERIFIED and (ROOT / "static/posters" / name).is_file():
        return url_for("static",filename="posters/"+name)
    # Public builds reference official poster URLs.
    if src == POSTERS.get(kind, {}).get(title) and src.startswith(
        ("https://www.kobis.or.kr/common/mast/movie/", "https://www.kopis.or.kr/upload/pfmPoster/")
    ):
        return src
    return ""

@app.template_global()
def stamp(dt):
    days = (dt.date() - datetime.now(svc.KST).date()).days
    label = {0:"오늘",1:"내일"}.get(days,dt.strftime("%m.%d") + "(" + "월화수목금토일"[dt.weekday()] + ")")
    return label + dt.strftime(" %H:%M")


@app.template_global()
def showtime(dt):
    return dt.strftime("%Y.%m.%d") + " (" + "월화수목금토일"[dt.weekday()] + ")" + dt.strftime(" %H:%M")

app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], MAX_CONTENT_LENGTH=65536,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


def db():
    if "conn" not in g:
        if not db_slots.acquire(timeout=5):
            abort(503, "접속이 몰렸습니다. 잠시 후 다시 시도해 주세요.")
        g.has_db_slot = True
        g.conn = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row,
                                 connect_timeout=5)
        g.conn.execute("SET TIME ZONE 'Asia/Seoul'")
    return g.conn


@app.teardown_appcontext
def close_db(error):
    conn = g.pop("conn", None)
    try:
        if conn is not None:
            conn.close()
    finally:
        if g.pop("has_db_slot", False):
            db_slots.release()


@app.before_request
def identify():
    if request.endpoint == "static":
        return
    if request.endpoint == "check_assignment" and (
        "csrf" not in session or not hmac.compare_digest(
            request.headers.get("X-SeatRelay-Session","").encode(), session["csrf"].encode()
        )
    ):
        return "", 401
    if request.method == "POST":
        if "csrf" not in session or not hmac.compare_digest(request.form.get("csrf", "").encode(), session["csrf"].encode()):
            abort(400, "화면을 새로 고친 후 다시 시도해 주세요.")
    session.setdefault("csrf", secrets.token_urlsafe(24))
    g.user = None
    g.assignments = []
    if "uid" in session:
        g.user = svc.query(db(),25,session["uid"]).fetchone()

    if (g.user and g.user["role"] == "VIEWER" and request.method == "GET"
            and request.endpoint in {"index", "show", "mine"}):
        g.assignments = svc.pending_assignments(db(), g.user["user_id"])


@app.after_request
def private_pages(response):
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


def role(required):
    def decorate(func):
        @wraps(func)
        def secured(*args, **kwargs):
            if not g.user:
                return redirect(url_for("login",dest="mine") if request.endpoint=="mine" else url_for("login"))
            if g.user["role"] != required:
                abort(403, "이 계정에는 해당 권한이 없습니다.")
            return func(*args, **kwargs)
        return secured
    return decorate


@app.errorhandler(svc.RuleError)
def domain_error(error):
    return render_template("error.html", message=str(error)), 409


@app.errorhandler(psycopg.IntegrityError)
def constraint_error(error):
    return render_template("error.html", message="중복된 값 또는 잘못된 참조입니다. 입력을 확인해 주세요."), 409


@app.errorhandler(psycopg.errors.DeadlockDetected)
def contention(error):
    return render_template("error.html", message="동시 요청이 충돌했습니다. 다시 시도해 주세요."), 409


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(503)
def bad_request(error):
    return render_template("error.html", message=error.description), error.code


@app.errorhandler(psycopg.errors.LockNotAvailable)
def busy(error):
    return render_template("error.html",message="다른 요청이 처리 중입니다. 잠시 후 내역을 확인하고 다시 시도해 주세요."), 409


@app.errorhandler(psycopg.OperationalError)
def database_unavailable(error):
    return render_template("error.html", message="DB 연결 또는 처리에 실패했습니다. 연결을 확인하고 내역을 조회해 주세요."), 503


@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        row = svc.query(db(),26,request.form["login"].strip()).fetchone()
        if not row or not check_password_hash(row["password_hash"], request.form["password"]):
            return render_template("login.html", error="아이디 또는 비밀번호를 확인해 주세요."), 401
        session.clear()
        session.update(uid=row["user_id"],csrf=secrets.token_urlsafe(24))
        if row["role"] == "VIEWER" and request.args.get("dest") == "mine":
            return redirect(url_for("mine"))
        pid = request.args.get("pid", type=int)
        if row["role"] == "VIEWER" and pid and 0 < pid < 2**63:
            seat = request.args.get("seat","")
            if svc.query(db(),27,pid).fetchone():
                return redirect(url_for("show",pid=pid,seat=seat or None))
        return redirect(url_for("admin" if row["role"] == "ADMIN" else "index"))
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.get("/assignments/pending")
def check_assignment():
    if not g.user or g.user["role"] != "VIEWER":
        return "", 401
    g.assignments = svc.pending_assignments(db(),g.user["user_id"])
    if not g.assignments:
        return "", 204
    return render_template("assignment.html")


@app.post("/assignments/seen")
@role("VIEWER")
def mark_seen():
    try:
        ids = [int(value) for value in request.form.getlist("booking_id")]
    except ValueError:
        abort(400)
    if not 1 <= len(ids) <= 50 or any(i <= 0 or i >= 2**63 for i in ids):
        abort(400)
    svc.acknowledge_assignments(db(), g.user["user_id"], ids)
    if request.headers.get("X-SeatRelay") == "dialog":
        return "", 204
    return redirect(url_for("mine"), 303)


def highlights(rows):
    # 추천은 현재 조회되는 작품/회차에서만 선택한다.
    featured = []
    for title, theme in (("어벤져스: 둠스데이","doom"), ("듄: 파트 3","sand"), ("한스 짐머 영화음악 콘서트","orbit"), ("미세스 다웃파이어","blue"),
                         ("호두까기 인형 파도 위의 클라라","winter"), ("로미오와 줄리엣","velvet")):
        match = next((r for r in rows if r["title"] == title and poster(r["genre"], title)), None)
        if match:
            featured.append((match, theme))
    return featured


@app.get("/")
def index():
    keyword = request.args.get("q","").strip()[:120]
    kind = request.args.get("kind","")
    day = request.args.get("day","")
    if kind and kind not in KINDS:
        abort(400)
    try:
        selected = date.fromisoformat(day) if day else None
    except ValueError:
        abort(400,"날짜를 확인해 주세요.")
    try:
        page = int(request.args.get("page","1"))
        if not 1 <= page <= 100000 or (not kind and page != 1):
            raise ValueError
    except ValueError:
        abort(400,"페이지 번호를 확인해 주세요.")
    today = datetime.now(svc.KST).date()
    soon=kind=="영화" and request.args.get("soon")=="1"
    # 포스터가 없는 기존 DB 작품은 순번과 페이지 수를 계산하기 전에 제외한다.
    matches=svc.query(db(),4,*svc.bounds(selected,selected),keyword,kind,kind,
                      True,svc.PAGE_SIZE,None,0).fetchall()
    sections={"영화":[], "개봉 예정":[], **{k:[] for k in KINDS if k!="영화"}}
    for row in matches:
        genre,title=row["genre"],row["title"]
        if not poster(genre,title):
            continue
        f=FILMS.get(title) if genre=="영화" else None
        future=bool(f and f["release"]>today)
        if soon and not future:
            continue
        sections["개봉 예정" if not kind and future else genre].append(row)

    def film_key(row):
        f=FILMS.get(row["title"])
        if not f: return (2,0,row["starts_at"],row["performance_id"])
        d=f["release"].toordinal()
        return (0,-d,f["idx"]) if f["release"]<=today else (1,d,f["idx"])
    for key in ("영화","개봉 예정"):
        sections[key].sort(key=film_key)
    start=(page-1)*svc.PAGE_SIZE
    rows=[]
    for key,items in sections.items():
        visible=items[start:start+svc.PAGE_SIZE]
        for item in visible:
            item["total"]=len(items)
        sections[key]=visible
        rows.extend(visible)
    if page>1 and not rows:
        abort(404,"해당 페이지가 없습니다.")
    pages = (rows[0]["total"] + svc.PAGE_SIZE - 1)//svc.PAGE_SIZE if kind and rows else 1
    return render_template("index.html", sections={k:v for k,v in sections.items() if v},
                           featured=highlights(rows) if not (kind or keyword or day) else [],
                           films=FILMS, today=today, soon=soon, kind=kind, keyword=keyword, day=day, page=page, pages=pages,
                           page_numbers=range(max(1,page-2),min(page+2,pages)+1))


@app.get("/shows/<int:pid>")
def show(pid):
    if not 0 < pid < 2**63:
        abort(404)
    info = svc.query(db(),27,pid).fetchone()
    if not info:
        abort(404, "회차를 찾을 수 없습니다.")
    times = svc.query(db(),28,info["concert_id"]).fetchall()
    uid = g.user["user_id"] if g.user and g.user["role"] == "VIEWER" else None
    seats = svc.browse(db(),"",None,1,pid,viewer=uid)
    own = next((s for s in seats if s["mine"] or s["my_pos"]),None)
    groups = [(key,list(items)) for key,items in groupby(seats,key=lambda s:s["seat_code"].split("-")[0])]
    return render_template("show.html", film=FILMS.get(info["title"]) if info["genre"]=="영화" else None, info=info, times=times, groups=groups, own=own, available=sum(s["available"] for s in seats),
                           total=len(seats), opened=info["starts_at"]>datetime.now(svc.KST))


@app.post("/shows/<int:pid>/<action>")
@role("VIEWER")
def select_seat(pid,action):
    uid = g.user["user_id"]
    code = request.form["seat"]
    try:
        if action == "book":
            number = svc.book_seat(db(),uid,pid,code)
            flash(f"{code} 예매가 확정되었습니다. 예매 번호 {number}")
        elif action == "wait":
            if request.form.get("agree") != "yes":
                abort(400, "취소표 자동 배정에 동의해 주세요.")
            svc.join_queue(db(),uid,pid,code)
            flash(f"{code} 대기를 신청했습니다.")
        else:
            abort(404)
    except svc.SeatChanged as error:
        flash(str(error),"conflict")
        return redirect(url_for("show",pid=pid,seat=code),303)
    return redirect(url_for("mine"),303)


@app.get("/mine")
@role("VIEWER")
def mine():
    bookings, waits, targets = svc.my_activity(db(),g.user["user_id"],include_targets=True)
    now = datetime.now(svc.KST)
    upcoming = sorted((b for b in bookings if not b["cancelled_at"] and b["starts_at"] > now),
                      key=lambda b: b["starts_at"])
    waiting = [w for w in waits if w["state"] == "WAITING" and w["starts_at"] > now]
    past = [b for b in bookings if b["cancelled_at"] or b["starts_at"] <= now]
    old_waits = [w for w in waits if w["state"] != "WAITING" or w["starts_at"] <= now]
    return render_template("mine.html", bookings=upcoming, waits=waiting, targets=targets,
                           past=past, old_waits=old_waits)


@app.post("/shows/<int:pid>/booking/<int:bid>/cancel")
@role("VIEWER")
def cancel(pid,bid):
    svc.cancel_booking(db(),g.user["user_id"],pid,bid)
    flash("예매가 취소되었습니다.")
    return redirect(url_for("mine"),303)


@app.post("/shows/<int:pid>/queue/<int:wid>/<action>")
@role("VIEWER")
def update_queue(pid,wid,action):
    if action not in ("move","cancel"):
        abort(404)
    target = request.form["target"] if action == "move" else None
    svc.change_wait(db(),g.user["user_id"],pid,wid,target)
    flash("새 좌석 대기열에 등록했습니다." if target else "대기를 철회했습니다.")
    return redirect(url_for("mine"),303)


@app.post("/admin/renew")
@role("ADMIN")
def renew():
    if request.form.get("confirm") != "yes":
        abort(400,"시연 회차 추가에 동의해 주세요.")
    result = svc.renew_catalog(db(),POSTERS)
    flash(f"시연 회차 {result['shows']}개와 좌석 {result['seats']}개를 추가했습니다.")
    return redirect(url_for("admin"),303)


@app.route("/admin",methods=["GET","POST"])
@role("ADMIN")
def admin():
    if request.method == "POST":
        try:
            starts = datetime.fromisoformat(request.form["starts"]).replace(tzinfo=svc.KST)
            cid = int(request.form["concert"]) if request.form.get("concert") else None
        except ValueError:
            abort(400,"공연과 시작 시각을 확인해 주세요.")
        codes = request.form["seats"].replace(","," ").upper().split()
        title = request.form.get("title","").strip()
        kind = request.form.get("genre") or "공연"
        pid = svc.create_performance(db(), title,starts,codes,cid,genre=kind)
        flash(str(pid), "created")
        return redirect(url_for("admin"),303)
    try:
        since = date.fromisoformat(request.args["since"]) if request.args.get("since") else None
        until = date.fromisoformat(request.args["until"]) if request.args.get("until") else None
    except ValueError:
        abort(400,"통계 기간을 확인해 주세요.")
    if since and until and since > until:
        abort(400,"종료일은 시작일 이후로 지정해 주세요.")
    filter_kind = request.args.get("genre","")
    if filter_kind and filter_kind not in KINDS:
        abort(400,"장르를 확인해 주세요.")
    stats, groups = svc.reports(db(), since, until, filter_kind)
    capacity = sum(r["capacity"] for r in stats)
    booked = sum(r["booked"] for r in stats)
    waiting = sum(r["waiting"] for r in stats)
    issued = sum(row["issued"] for row in stats)
    cancelled = sum(row["cancelled"] for row in stats)
    assigned = sum(row["assigned"] for row in stats)
    popular = sorted((r for r in stats if r["waiting"]),key=lambda r:-r["waiting"])[:5]
    return render_template("admin.html",issued=issued,cancelled=cancelled,assigned=assigned,popular=popular,
                            stats=stats,groups=groups, since=since,until=until,
                           capacity=capacity,booked=booked,waiting=waiting,
                           genres=KINDS,filter_kind=filter_kind,
                           concerts=svc.query(db(),29).fetchall())
