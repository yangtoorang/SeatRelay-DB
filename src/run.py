"""Run the web application or isolated checks against a configured PostgreSQL 16 DB."""
import argparse
from getpass import getpass
import os
from pathlib import Path
import secrets
import subprocess
import sys

from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[1]
KEYS = {"PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD", "SECRET_KEY", "WEB_PORT"}
CASES = {
    "normal": ["01_setup_search_reserve", "03_fifo_assignment"],
    "concurrent": ["02_two_connections_one_seat", "30_simultaneous_cancel"],
    "invalid": ["13_duplicate_and_bad_admin_input", "08_failed_move_preserves_position"],
    "rollback": ["12_interrupted_connection", "04_database_failure_rolls_back"],
}


def settings():
    """Plain KEY=value, with environment variables taking precedence."""
    path = ROOT / ".env"
    if path.exists():
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, sep, value = line.partition("=")
            if not sep or key.strip() not in KEYS:
                raise SystemExit(f".env {number}행의 설정 이름을 확인하세요.")
            os.environ.setdefault(key.strip(), value)
    required = ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER")
    if any(not os.environ.get(k) for k in required):
        raise SystemExit("저장소 루트에 .env.example을 .env로 복사한 뒤 접속 정보를 입력하세요.")
    password = os.environ.pop("PGPASSWORD", "")
    if not password and sys.stdin.isatty():
        password = getpass("PostgreSQL 비밀번호 > ")
    os.environ["DATABASE_URL"] = make_conninfo(
        host=os.environ["PGHOST"], port=os.environ["PGPORT"],
        dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"], password=password,
        options="-csearch_path=public -cTimeZone=Asia/Seoul", connect_timeout=5,
    )
    os.environ["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true", help="임시 스키마에서 전체 테스트 실행")
    group.add_argument("--demo", choices=CASES, help="시연 상황 한 가지 실행")
    args = parser.parse_args()
    settings()
    if args.verify or args.demo:
        tests = [f"Verification.test_{case}" for case in CASES.get(args.demo, [])]
        command = [sys.executable, "-X", "utf8", "-u", str(ROOT / "src" / "verify.py"), *tests]
        return subprocess.call(command)
    from app import app
    app.run(host="127.0.0.1", port=int(os.getenv("WEB_PORT", "5056")), threaded=True,
            debug=False, use_reloader=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
