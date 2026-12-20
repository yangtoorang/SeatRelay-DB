# SeatRelay

SeatRelay는 공연 회차별로 원하는 좌석을 예매하거나 그 자리의 취소표를 기다릴 수 있는 웹 앱입니다.<br>
예매를 취소하면 대기 1번인 관객에게 같은 자리가 자동으로 배정됩니다.<br>
관리자는 작품과 회차, 좌석을 등록하고 좌석별 대기 인원과 장르별 예매율을 확인할 수 있습니다.

[최종 보고서](docs/SeatRelay_report.pdf) · [LaTeX 원본](docs/SeatRelay_report.tex) · [사용자 시나리오](docs/SeatRelay_user-scenario.md) · [ERD](docs/SeatRelay_erd.pdf) · [명세서](docs/SeatRelay_spec.xlsx) · [발표자료](slides/SeatRelay_slides.pdf)

## 발표 영상

[SeatRelay 발표 영상 보기 · 4분 26초](https://youtu.be/QGyRuoaKDhE)

<a id="demo-video"></a>

## 시연 동영상

[SeatRelay 시연 영상 보기 · 6분 22초](https://youtu.be/WwK7SdqNTtI)

아래 시간을 누르면 해당 장면부터 재생됩니다. 시연에서는 A가 예매한 A-01에 B와 C가 차례로 대기합니다. 두 사람 모두 대기 신청 때 자동 배정에 동의합니다.

| 영상 바로가기 | 확인할 장면 | 결과 |
|---|---|---|
| [02:52](https://youtu.be/WwK7SdqNTtI?t=172s) | [취소표 자동 배정](docs/demo_confirmed.png) | A가 취소하면 B의 예매가 확정되고 C는 대기 1번이 됩니다. |
| [03:39](https://youtu.be/WwK7SdqNTtI?t=219s) | 관리자 회차별 현황 | 총 3석 중 확정 1석, 잔여 2석, 대기 1명, 예매율 33.3%입니다. |
| [04:04](https://youtu.be/WwK7SdqNTtI?t=244s) | [중복 좌석 코드 입력](docs/demo_invalid.png) | 같은 좌석을 두 번 입력하면 회차 등록을 거절합니다. |
| [05:05](https://youtu.be/WwK7SdqNTtI?t=305s) | [동시 예매와 중복 취소](docs/demo_concurrency.png) | 예매 요청 2건 중 1건만 성공하고, 중복 취소 시 자동 배정도 한 번만 일어납니다. |
| [05:44](https://youtu.be/WwK7SdqNTtI?t=344s) | [커밋 전 연결 종료와 롤백](docs/demo_rollback.png) | 다른 DB 연결에서 조회하면 A의 예매가 그대로 남아 있고 B는 1번, C는 2번입니다. |
| [06:04](https://youtu.be/WwK7SdqNTtI?t=364s) | 전체 테스트 결과 | 30건 모두 통과했습니다. |

## 실행 환경

- PostgreSQL 16과 `psql`, Python 3.12, Flask 3.1.3, Psycopg 3.3.9, tzdata
- HTML, CSS, JavaScript, Jinja를 사용합니다. 시간과 날짜는 한국 표준시로 처리합니다.
- 기본 실행 주소는 [http://127.0.0.1:5056](http://127.0.0.1:5056)입니다.

## 빈 데이터베이스에서 실행하기

Windows에서 시연만 하려면 `start.cmd`를 실행하면 됩니다. 아래는 PostgreSQL을 직접 설치한 경우의 실행 순서입니다.

저장소 최상위 폴더에서 실행합니다. 이미 같은 이름의 DB가 있다면 새 이름을 정하고 `.env`의 `PGDATABASE`에도 같은 이름을 넣으세요. 초기화 명령은 빈 DB에 한 번만 실행합니다. 로컬 PostgreSQL의 기본 관리 역할 `postgres`와 포트 5432를 사용합니다.

### 1. 스키마 생성과 초기 데이터 입력

```sh
createdb -h 127.0.0.1 -p 5432 -U postgres seatrelay
psql -X -h 127.0.0.1 -p 5432 -U postgres -d seatrelay -v ON_ERROR_STOP=1 --single-transaction -f sql/schema.sql -f sql/seed.sql -f sql/catalog.sql
```

`schema.sql`이 테이블 6개와 인덱스를 정의합니다. `seed.sql`은 가상 계정 5개와 예시 공연 1회, 32석을 만듭니다. `catalog.sql`은 홈 화면에 표시할 포스터 작품과 시연용 회차를 추가합니다. 실제 예매처나 결제 서비스와 연결되지 않습니다.

### 2. 접속 정보 설정과 프로그램 실행

Python 3.12가 설치돼 있어야 합니다. 처음에만 `.env.example`을 복사합니다. 접속 정보가 기본값과 다르면 `.env`에서 바꾸세요. `PGPASSWORD`를 비워 두면 터미널에서 실행할 때 비밀번호를 입력받습니다. 환경변수가 파일보다 우선합니다. `SECRET_KEY`가 비어 있으면 실행마다 새 세션 키를 생성합니다.

**Windows PowerShell**

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r src/requirements.txt
.\.venv\Scripts\python.exe src/run.py
```

**Linux 또는 macOS**

```bash
test -f .env || cp .env.example .env
python3.12 -m venv .venv
.venv/bin/python -m pip install -r src/requirements.txt
.venv/bin/python src/run.py
```

실행 후 브라우저에서 [SeatRelay](http://127.0.0.1:5056/)를 엽니다. 처음 실행했다면 장르를 뮤지컬로 선택하고 **두 도시 이야기**를 검색합니다. 검색 결과는 한 작품이고, 첫 회차의 좌석도에는 48석이 보입니다. 종료할 때는 터미널에서 Ctrl+C를 누릅니다.

수동 설치 직후 홈 화면이 비어 있다면 `catalog.sql`을 빠뜨렸는지 확인하세요. 초기화할 때 이 파일을 생략한 경우에만 다음 명령으로 작품 목록을 추가합니다.

```sh
psql -X -h 127.0.0.1 -p 5432 -U postgres -d seatrelay -v ON_ERROR_STOP=1 --single-transaction -f sql/catalog.sql
```

<details>
<summary>Windows 전용 간편 실행과 학교 서버 접속</summary>

- `start.cmd`는 Python 3.12 또는 uv와 인터넷 연결이 있는 Windows x64 PC에서 별도 로컬 PostgreSQL을 준비합니다. 데이터는 기본적으로 `%LOCALAPPDATA%\SeatRelay`에 남습니다. 이 방식에서는 위 수동 설정을 생략합니다. 앱 종료 후 `verify.cmd`를 실행하면 자체 DB의 임시 스키마로 테스트하고 `verification-local.txt`를 저장합니다.
- `school.cmd`는 학교 계정과 서버 주소를 입력받습니다. SSH 터널 방식을 권장합니다. 학교 DB의 `seatrelay` 스키마에 연결하며 PC의 [5058 포트](http://127.0.0.1:5058/)에서 확인합니다. 서버 안에서 직접 실행할 때는 `python src/school.py --on-server --web-port 60508`을 사용합니다. 학교 DB에는 위의 로컬 DB 생성 명령을 실행하지 않습니다.
- DB 비밀번호와 세션 키는 저장소에 올리지 않습니다. `.env`는 버전 관리 대상에서 제외됩니다.

</details>

## 네 가지 시연과 검증

시연에는 관리자 `admin`과 관객 `guest_a`, `guest_b`, `guest_c`, `guest_d`를 사용합니다. 웹 로그인 암호는 모두 `SeatRelay-demo!`입니다. DB 계정과는 별개입니다. 계정별로 브라우저 프로필을 분리하거나 로그아웃 후 계정을 바꿉니다.

### 영상과 같은 Windows 간편 실행 환경

로컬 웹 앱을 실행한 창에서 Ctrl+C로 앱을 종료합니다. 프로젝트 루트에서 PowerShell을 열고 `.\verify.cmd`를 실행합니다. 테스트가 끝나면 아무 키나 눌러 PowerShell로 돌아온 뒤 아래 명령으로 결과를 확인합니다.

```powershell
$log = Get-Content .\verification-local.txt -Encoding UTF8
$log | Select-String 'TEST-02|TEST-30'
$log | Select-String 'TEST-12|TEST-04'
$log | Select-String '^Ran 30|^OK$|^FAIL|^ERROR' -CaseSensitive
```

Ctrl+C는 웹 앱을 종료하는 데 사용합니다. 커밋 직전에 DB 연결을 끊고 다른 연결로 예매와 순번을 확인하는 과정은 TEST-12가 자동으로 수행합니다.

### 수동 설치 환경에서 상황별로 실행하기

아래 명령은 수동 설치한 DB에서 실행합니다. 테스트에는 스키마 생성 권한이 필요합니다. 실행할 때마다 `sr_test_`로 시작하는 임시 스키마를 만들고 종료 시 정리합니다. 운영 테이블과 분리해 제약 위반 및 연결 중단을 재현합니다.

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe src/run.py --demo normal
.\.venv\Scripts\python.exe src/run.py --demo concurrent
.\.venv\Scripts\python.exe src/run.py --demo invalid
.\.venv\Scripts\python.exe src/run.py --demo rollback
.\.venv\Scripts\python.exe src/run.py --verify
```

**Linux 또는 macOS**

```bash
.venv/bin/python src/run.py --demo normal
.venv/bin/python src/run.py --demo concurrent
.venv/bin/python src/run.py --demo invalid
.venv/bin/python src/run.py --demo rollback
.venv/bin/python src/run.py --verify
```

| 상황 | 재현 절차 | 확인할 결과 |
|---|---|---|
| 정상 실행 및 검증 | 관리자가 뮤지컬 ‘두 도시 이야기’에 새 회차를 열고 좌석 3개(A-01, A-02, B-01)를 등록합니다. A가 A-01을 예매하고 B와 C가 차례로 대기한 뒤 A가 취소합니다. | B에게 자동 배정 알림이 표시되고 C가 1번이 됩니다. 세 좌석 중 확정 1석, 잔여 2석, 대기 1명, 예매율 33.3%입니다. TEST-01, 03에서 좌석과 내역을 조회합니다. |
| 동시 트랜잭션 | `concurrent`에서는 두 DB 연결로 같은 좌석에 동시에 예매를 요청합니다. 같은 예매를 두 번 취소하는 상황도 따로 확인합니다. | TEST-02는 성공 1건, 거절 1건과 유효 예매 1건을 확인합니다. TEST-30은 자동 배정이 한 번만 발생하는지 검사합니다. |
| 잘못된 입력 | 관리자 화면에서 다른 시작 시각을 고르고 `A-01, A-01`로 등록을 시도한 뒤 회차 목록을 다시 조회합니다. `invalid`는 빈 목록과 형식 오류, 잘못된 대기 이동도 검사합니다. | TEST-13에서 잘못 등록된 공연은 0건입니다. TEST-08에서 세 요청을 거절한 후에도 기존 대기 1번이 유지됩니다. |
| 실행 중 중단과 롤백 | `rollback`이 취소와 대기 상태 변경 후 커밋 전에 DB 연결을 닫습니다. 별도 사례에서 새 예매 삽입 시 CHECK 위반을 유도합니다. | TEST-12와 TEST-04에서 독립 연결로 A의 원래 예매, B 1번, C 2번을 확인합니다. |

전체 테스트는 `--verify`로 실행합니다. [12월 20일 재검증](https://github.com/yangtoorang/SeatRelay-DB/actions/runs/50594099583)에서 30건과 시연 4개가 모두 통과했습니다. [검증 절차](docs/verification.md), [테스트 30건의 실행 기록과 EXPLAIN](docs/verification.txt), [학교 스키마 점검 SQL](docs/check.sql)을 참고하세요. 아래 SQL은 수동 설치 DB에서 실행하며 같은 좌석을 중복 예매한 행이 없으면 0행을 반환합니다.

```sql
SELECT performance_id, seat_code, COUNT(*) AS active_count
FROM booking
WHERE cancelled_at IS NULL
GROUP BY performance_id, seat_code
HAVING COUNT(*) > 1;
```

## 설계와 소스

홈에서 작품을 검색하면 [index()](src/app.py)가 QRY-04로 조건에 맞는 작품별 첫 회차를 찾습니다. 회차를 선택하면 `show()`가 [browse()](src/service.py)를 통해 QRY-05로 좌석별 예매 가능 여부와 대기 순번을 조회합니다.

`seat`의 기본 키는 회차와 좌석 코드의 조합입니다. 예매 취소와 첫 대기자의 예매 확정은 한 트랜잭션으로 처리합니다. [업무 함수](src/service.py)는 쓰기 전 회차 행을 잠근 뒤 예매와 대기를 다시 검사합니다. [질의 29개](src/queries.json) 중 QRY-13은 해당 좌석의 대기자 중 `wait_id`가 가장 작은 한 명을 선택합니다. 순번은 QRY-15에서 조회할 때 계산합니다.

| 경로 | 내용 |
|---|---|
| [src](src/) | 웹 요청 처리, 업무 함수, SQL, 화면 템플릿, 정적 파일, 실행기와 테스트 |
| [sql](sql/) | 스키마, 가상 데이터, 시연 목록, 이전 버전 이관 SQL |
| [docs](docs/) | 요구사항과 테스트 명세, ERD, 보고서 원본과 첨부 그림, 실행 기록 |
| [slides](slides/) | 발표용 PDF 12장 |

### 보고서 다시 만들기

XeLaTeX와 한글 ko.TeX, Noto CJK 또는 은글꼴이 설치된 환경에서 아래 명령을 실행합니다. Overleaf에서는 `docs` 안의 파일들을 같은 폴더에 올리고 `SeatRelay_report.tex`를 주 문서로 지정한 다음 XeLaTeX를 선택합니다.

```sh
cd docs
xelatex -no-shell-escape -halt-on-error SeatRelay_report.tex
xelatex -no-shell-escape -halt-on-error SeatRelay_report.tex
```

### 자료 출처

작품 목록은 [영화 상영 정보](https://matine.day/movies/)와 [공연 목록](https://festival.ttpk.co.kr/performances/month/2026-12)을 참고했습니다. 포스터는 영화진흥위원회(KOBIS)와 공연예술통합전산망(KOPIS)에서 불러옵니다. 이미지를 보려면 인터넷에 연결해야 합니다. [이미지 출처](src/posters.json)와 [화면 표시 기준](docs/films.md)을 함께 제공합니다.
