"""과거 버전의 예매 내역에 개봉일을 표시하기 위한 메타데이터."""
from pathlib import Path
from datetime import datetime,date,timedelta,time
import json
from zoneinfo import ZoneInfo
KST=ZoneInfo("Asia/Seoul")
DATA=json.loads(Path(__file__).with_name("films.json").read_text(encoding="utf-8"))
FILMS={f["title"]:dict(f,release=datetime.strptime(f["date"],"%Y%m%d").date(),idx=i)
       for i,f in enumerate(DATA)}
