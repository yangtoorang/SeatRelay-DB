"""학교 PostgreSQL에만 연결하는 SeatRelay 실행기. 로컬 DB는 실행하지 않는다."""
import argparse
from contextlib import contextmanager
from getpass import getpass
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
import webbrowser

import psycopg
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parent
SQL_DIR = ROOT.parent / "sql"
HOST = os.environ.get("SCHOOL_HOST", "").strip()
TABLES = {"app_user", "concert", "performance", "seat", "booking", "wait_entry"}
LOCAL_PORT = 5058


def choose(prompt, choices):
    while True:
        answer = input(prompt).strip()
        if answer in choices:
            return answer
        print("화면에 표시된 번호를 입력하세요.")


@contextmanager
def endpoint(user, on_server=False):
    if on_server:
        yield "127.0.0.1", 5433
        return
    host = HOST or input("실습 서버 주소 > ").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", host):
        raise SystemExit("서버 주소를 확인하세요.")
    method = choose("접속 방법  [1] SSH 터널(권장)  [2] 직접 접속(암호화 없음) > ", ("1", "2"))
    if method == "2":
        yield host, 15433
        return

    # 기존 터널과 포트가 겹치지 않도록 운영체제가 고른 로컬 포트를 사용한다.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    print("SSH 연결 중입니다. password가 뜨면 현재 리눅스 비밀번호를 입력하세요.", flush=True)
    command = ["ssh", "-N", "-T", "-o", "ExitOnForwardFailure=yes",
               "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=30",
               "-L", f"127.0.0.1:{port}:127.0.0.1:5433", "-p", "22222", f"{user}@{host}"]
    try:
        tunnel = subprocess.Popen(command)
    except FileNotFoundError:
        raise SystemExit("OpenSSH를 찾지 못했습니다. Windows OpenSSH 클라이언트를 확인하세요.")
    try:
        deadline = time.monotonic() + 120
        while True:
            if tunnel.poll() is not None:
                raise SystemExit("SSH 연결 실패. 위 메시지와 리눅스 계정, 네트워크를 확인하세요.")
            if time.monotonic() > deadline:
                raise SystemExit("SSH 연결 시간이 초과되었습니다.")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    break
            except OSError:
                time.sleep(0.2)
        print("SSH 터널 연결 성공")
        yield "127.0.0.1", port
    finally:
        if tunnel.poll() is None:
            tunnel.terminate()
            tunnel.wait(timeout=5)


def connection_info(host, port, user, password):
    return make_conninfo(host=host, port=port, dbname=user, user=user, password=password,
                         application_name="SeatRelay", connect_timeout=8, client_encoding="UTF8",
                         options="-csearch_path=seatrelay -cTimeZone=Asia/Seoul -clock_timeout=8s")


def check_identity(conn, user):
    name, role, version, exists = conn.execute("""
        SELECT current_database(), current_user, current_setting('server_version'),
               to_regnamespace('seatrelay') IS NOT NULL
    """).fetchone()
    if (name, role) != (user, user):
        raise SystemExit("DB 또는 사용자 이름이 입력한 아이디와 달라 중단했습니다.")
    print(f"DB 접속 성공  |  PostgreSQL {version}  |  DB {name}  |  사용자 {role}")
    print("seatrelay 스키마가 있습니다." if exists else "seatrelay 스키마는 아직 없습니다.")


def new_password(old):
    while True:
        value = getpass("새 DB 비밀번호(다른 서비스와 겹치지 않게) > ")
        if not value or value == old or "\x00" in value:
            print("기존과 다른 비밀번호를 입력하세요.")
        elif value != getpass("새 DB 비밀번호 다시 입력 > "):
            print("입력한 비밀번호가 서로 다릅니다.")
        else:
            return value


def initialize(conn):
    # 전용 스키마에서만 작업한다. 기존 데이터가 있으면 시드도 다시 넣지 않는다.
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(8165310)")
        conn.execute("SET LOCAL search_path TO seatrelay")
        if not conn.execute("SELECT to_regnamespace('seatrelay') IS NOT NULL").fetchone()[0]:
            conn.execute("CREATE SCHEMA seatrelay")
        tables = {r[0] for r in conn.execute("""
            SELECT relname FROM pg_class WHERE relnamespace='seatrelay'::regnamespace
            AND relkind IN ('r','p','v','m','f')
        """)}
        if not tables:
            for filename in ("schema.sql", "seed.sql", "catalog.sql"):
                conn.execute((SQL_DIR / filename).read_text(encoding="utf-8"))
        elif not TABLES.issubset(tables):
            raise SystemExit("기존 seatrelay 스키마에 일부 테이블이 없습니다. 원본을 보호하기 위해 중단했습니다.")
        conn.execute((SQL_DIR / "migrate_notifications.sql").read_text(encoding="utf-8"))
        counts = conn.execute("""
            SELECT (SELECT count(*) FROM app_user) AS accounts,
                   (SELECT count(genre) FROM concert) AS works,
                   (SELECT count(*) FROM performance) AS shows,
                   (SELECT count(*) FROM seat) AS seats,
                   (SELECT count(*) FROM booking) AS bookings,
                   (SELECT count(*) FROM wait_entry) AS waits
        """).fetchone()
    print("기존 테이블 유지" if tables else "테이블 6개와 시연 데이터 생성 완료")
    print("계정 {}개 · 작품 {}개 · 회차 {}개 · 좌석 {}개 · 예매 이력 {}건 · 대기 이력 {}건".format(*counts))


def serve(dsn, on_server, web_port):
    # DB 비밀번호는 현재 프로세스에서만 사용한다. 실행 인자와 파일에 기록하지 않는다.
    os.environ.update(DATABASE_URL=dsn, SECRET_KEY=secrets.token_hex(32))
    from app import app
    from werkzeug.serving import make_server
    app.config.update(SESSION_COOKIE_NAME="seatrelay_school_art", SCHOOL_DB=True)
    url = f"http://127.0.0.1:{web_port}/"
    with make_server("127.0.0.1", web_port, app, threaded=True) as server:
        print(f"학교 DB 연결 모드  |  {url}  |  종료하려면 Ctrl+C", flush=True)
        if not on_server:
            webbrowser.open(url)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description="SeatRelay 학교 DB 연결")
    parser.add_argument("--check", action="store_true", help="접속 확인 후 변경 없이 종료")
    parser.add_argument("--on-server", action="store_true", help="학교 리눅스 서버 안에서 실행하는 경우에만 사용")
    parser.add_argument("--web-port", type=int, help="학교 서버에서 사용할 웹 포트 60000~60999")
    args = parser.parse_args()
    if args.web_port is not None and (not args.on_server or not 60000 <= args.web_port <= 60999):
        parser.error("--web-port는 --on-server와 함께 60000~60999 범위에서 지정하세요.")
    web_port = (args.web_port or 60508) if args.on_server else LOCAL_PORT
    if not sys.stdin.isatty():
        raise SystemExit("비밀번호를 숨길 수 있는 터미널에서 직접 실행하세요.")
    print("SeatRelay · 학교 PostgreSQL 16    (비밀번호 입력 중에는 글자가 보이지 않습니다.)")
    user = input("학교 실습 서버 아이디 > ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", user):
        raise SystemExit("실습 서버 아이디를 확인하세요.")
    with endpoint(user, args.on_server) as (host, port):
        password = getpass("DB 비밀번호(처음이면 계정과 함께 받은 초기 비밀번호) > ")
        if not password or "\x00" in password:
            raise SystemExit("DB 비밀번호를 입력하세요.")
        dsn = connection_info(host, port, user, password)
        with psycopg.connect(dsn, autocommit=True) as conn:
            check_identity(conn, user)
            if args.check:
                return
            mode = choose("[1] 초기 DB 비밀번호 변경 후 실행  [2] 이미 변경함, 실행  [3] 확인만 하고 종료 > ",
                          ("1", "2", "3"))
            if mode == "3":
                return
            if mode == "1":
                updated = new_password(password)
                conn.pgconn.change_password(user.encode(), updated.encode())
                print("DB 비밀번호 변경 완료. 다음부터는 새 DB 비밀번호를 사용하세요.")
                dsn = connection_info(host, port, user, updated)
        with psycopg.connect(dsn, autocommit=True) as conn:
            check_identity(conn, user)
            initialize(conn)
        serve(dsn, args.on_server, web_port)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nSeatRelay를 종료했습니다.")
    except psycopg.Error as exc:
        print(f"DB 오류  {exc.sqlstate or ''}  {str(exc).splitlines()[0]}")
        print("인증 실패 시 DB 비밀번호를 확인하세요. 직접 접속 시간 초과 시 1번 SSH 터널을 사용하세요.")
        sys.exit(1)
    except OSError as exc:
        sys.exit(f"실행 오류  {exc}")
