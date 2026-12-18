"""Windows 시연 런처. PostgreSQL 데이터는 프로젝트 외부의 사용자별 폴더에 유지한다."""
import argparse
import os
import secrets
import shutil
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from tempfile import NamedTemporaryFile
import psycopg
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parent
SQL_DIR = ROOT.parent / "sql"
STATE = Path(os.environ.get("SEATRELAY_HOME", Path(os.environ["LOCALAPPDATA"]) / "SeatRelay"))
BIN = Path(find_spec("pgserver").origin).parent / "pginstall" / "bin"
DATA = STATE / "data"
PORT = 55439


def run(name,*args,check=True):
    return subprocess.run([str(BIN / (name+".exe")),*map(str,args)], cwd=STATE,check=check)


def read_secret(name):
    path=STATE / name
    try:
        with path.open("x",encoding="ascii") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text(encoding="ascii").strip()


def initialize(dsn):
    with psycopg.connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(8165310)")
        if not conn.execute("SELECT to_regclass('public.app_user')").fetchone()[0]:
            for filename in ("schema.sql","seed.sql"):
                conn.execute((SQL_DIR / filename).read_text(encoding="utf8"))

        for filename in ("migrate_genre.sql", "catalog.sql", "migrate_notifications.sql"):
            conn.execute((SQL_DIR / filename).read_text(encoding="utf8"))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args=parser.parse_args()
    STATE.mkdir(parents=True,exist_ok=True)
    if not str(STATE).isascii() or not str(BIN).isascii():
        raise SystemExit("Choose an ASCII SEATRELAY_HOME and virtual environment for PostgreSQL on Windows.")
    # The Windows pgserver wheel omits IANA zoneinfo. Supply the same TZif
    # files that Python uses so DB and application interpret Korean dates alike.
    zones = BIN.parent / "share" / "postgresql" / "timezone"
    if not (zones / "Asia" / "Seoul").is_file():
        source = Path(find_spec("tzdata").origin).parent / "zoneinfo"
        shutil.copytree(source, zones, dirs_exist_ok=True)
    password=read_secret("database.key")
    if not (DATA/"PG_VERSION").exists():
        with NamedTemporaryFile(dir=STATE,delete=False) as pw:
            pw.write(password.encode("ascii"))
        try:
            run("initdb","-D",DATA,"-U","seatrelay","--auth=scram-sha-256","--encoding=UTF8",
                "--locale=C","--pwfile="+pw.name)
        finally:
            Path(pw.name).unlink(missing_ok=True)
    status=run("pg_ctl","status","-D",DATA,check=False)
    started=status.returncode!=0
    if started:
        run("pg_ctl","-D",DATA,"-l",STATE/"postgres.log","-o",f"-h 127.0.0.1 -p {PORT}","-w","start")
    try:
        dsn=make_conninfo(user="seatrelay",password=password,host="127.0.0.1",port=PORT,dbname="postgres")
        os.environ.update(DATABASE_URL=dsn,SECRET_KEY=read_secret("session.key"),PGCLIENTENCODING="UTF8")
        if args.verify:
            subprocess.run([sys.executable,str(ROOT/"verify.py")],check=True)
        else:
            initialize(dsn)
            from app import app
            print("SeatRelay   http://127.0.0.1:5056",flush=True)
            import webbrowser
            from threading import Timer
            Timer(1.2, webbrowser.open, args=("http://127.0.0.1:5056/",)).start()
            app.run(host="127.0.0.1",port=5056,threaded=True,use_reloader=False)
    finally:
        if started:
            run("pg_ctl","-D",DATA,"-m","fast","-w","stop",check=False)


if __name__=="__main__":
    main()

