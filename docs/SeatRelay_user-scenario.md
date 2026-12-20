# SeatRelay · 공연 좌석 예매 및 좌석별 취소표 대기 시스템

데이터베이스체제 개인 프로젝트 | SeatRelay | 2026년 12월

같은 공연이라도 오후 2시의 A-01과 오후 7시의 A-01은 서로 다른 좌석이다. 관객이 오후 7시의 A-01에 대기를 신청했다면 그 회차의 그 자리가 취소될 때만 배정받는다. 예매 취소와 첫 대기자의 예매는 한 트랜잭션에서 처리한다. 같은 좌석에 두 사람이 동시에 예매를 시도해도 한 명만 성공해야 한다.

[ERD](SeatRelay_erd.pdf) · [상세 명세](SeatRelay_spec.xlsx) · [시연과 검증](verification.md) · [실행 기록](verification.txt) · [설치 방법](../README.md)

## 1. 사용자와 기능

| 사용자 | 수행 작업 | 제한 |
|---|---|---|
| 방문자 | 작품·회차·좌석 검색, 로그인 | 좌석 선택 시 로그인 안내를 받는다. |
| 관객 | 직접 예매, 대기 신청·변경·철회, 예매 취소, 배정 확인 | 본인의 내역만 변경한다. 다른 관객의 이름은 좌석도에 표시하지 않는다. |
| 관리자 | 작품·회차·좌석 등록, 시연 회차 보충, 기간·장르별 통계 조회 | 관리 계정에서는 관객 예매를 처리하지 않는다. |

### 유스케이스 다이어그램

[인쇄용 유스케이스 다이어그램](usecase.pdf)

취소된 좌석에 대기자가 있으면 첫 번째 대기자에게 자동으로 배정한다. 대기자가 없으면 빈자리로 돌아간다. 알림을 확인하는 시점과 관계없이 예매는 커밋할 때 확정된다.

```plantuml
@startuml
left to right direction
skinparam shadowing false
actor "방문자" as Guest
actor "관객" as Viewer
actor "관리자" as Admin
rectangle "SeatRelay" {
  usecase "작품과 좌석 조회" as Search
  usecase "로그인" as Login
  usecase "빈 좌석 예매" as Book
  usecase "취소표 대기 신청" as Wait
  usecase "대기 변경 / 철회" as Move
  usecase "예매 취소" as Cancel
  usecase "첫 대기자 자동 배정" as Assign
  usecase "내 예매와 대기 조회" as Mine
  usecase "배정 알림 확인" as Notice
  usecase "작품 / 회차 / 좌석 등록" as Create
  usecase "시연 회차 보충" as Renew
  usecase "운영 통계 조회" as Report
}
Guest -- Search
Guest -- Login
Viewer -- Login
Viewer -- Search
Viewer -- Book
Viewer -- Wait
Viewer -- Move
Viewer -- Cancel
Viewer -- Mine
Viewer -- Notice
Assign ..> Cancel : <<extend>>\n[해당 좌석에 대기자 존재]
Admin -- Login
Admin -- Create
Admin -- Renew
Admin -- Report
@enduml
```

## 2. 사용자 시나리오

A, B, C, D는 각각 `guest_a`부터 `guest_d`까지의 가상 관객이다. 아직 시작하지 않은 회차를 사용한다. SC-01과 SC-02는 같은 회차에서 이어서 진행하고, 나머지 시나리오는 각각 새 회차에서 시작한다.

### SC-01 · 회차 개설과 직접 예매

**REQ-01, 02, 03, 10**　관리자가 뮤지컬 ‘두 도시 이야기’에 내일 19:15 회차를 열고 A-01, A-02, B-01 세 좌석을 등록한다. 이미 같은 시각에 회차가 있으면 다른 시각을 고른다.

관객 A는 로그아웃 상태에서 작품명과 날짜로 회차를 찾는다. A-01을 누르면 로그인 안내가 뜬다. 로그인 후 A-01을 예매하면 출처가 `DIRECT`인 예매가 한 건 생긴다. A에게는 본인 좌석으로, 다른 관객에게는 예매 완료로 표시된다. 남은 좌석은 두 개다.

포스터가 없는 새 작품은 관리 화면의 ‘예매 화면 열기’ 링크로 들어갈 수 있다.

### SC-02 · 취소표 접수, 자동 배정, 확인

**REQ-04, 06, 07, 09**　B와 C가 차례로 A-01을 선택해 자동 배정에 동의한다. 신청 화면에는 예상 순번이 나온다. 접수가 끝나면 B는 1번, C는 2번을 확인한다. A가 본인 예매를 취소하면 첫 대기자인 B의 상태를 `ASSIGNED`로 변경하고 B에게 `WAITLIST` 예매를 한 건 발급한다. C는 1번으로 올라가며 알림은 받지 않는다.

B가 로그인하면 작품명, 회차, 좌석을 팝업으로 확인한다. 이미 로그인한 관객의 활성 화면에서도 약 20초마다 새 배정을 확인한다. 다른 대화상자가 열려 있거나 탭이 비활성 상태이면 조회를 미룬다. 읽음 요청이 성공한 예매는 다음 로그인 때 다시 표시하지 않는다.

### SC-03 · 같은 빈자리를 두 사람이 동시에 예매한 경우 (예외)

**REQ-02, 03, 04**　두 관객의 화면에 A-01이 빈자리로 보인다. 두 사람이 동시에 예매를 누르면 먼저 회차 잠금을 얻고 검사를 통과한 한 명만 예매에 성공한다. 두 번째 요청은 잠금이 풀린 뒤 좌석 상태를 다시 읽는다. 이때 두 번째 관객의 화면에는 A-01이 예매 완료로 표시된다. 관객은 예상 순번을 확인하고 별도로 동의해야 대기할 수 있다. 반대로 신청 직전에 좌석이 비었다면 직접 예매 여부를 다시 결정한다. 동의 없는 대기 요청은 거절한다.

### SC-04 · 대기 이동과 철회 (정상 및 예외)

**REQ-05, 07**　A-01과 A-02가 각각 예매된 상태에서 B는 A-01에, C는 A-02에 대기한다. B가 A-02로 옮기면 기존 행에 `CANCELLED`를 남기고 새 대기 번호를 발급한다. C는 1번, B는 2번이 된다. 이 상태에서 B가 철회하면 C만 남는다.

이동에 실패하는 경우는 B가 아직 A-01에서 기다리는 상태에서 확인한다. B가 같은 좌석이나 빈자리, 존재하지 않는 좌석으로 옮기려 하면 기존 대기의 취소도 롤백된다. B는 A-01에서 원래 순번을 유지한다.

### SC-05 · 배정 도중 DB 오류 또는 연결 종료 (예외)

**REQ-06**　A가 예매한 A-01에 B와 C가 순서대로 대기한다. 검증 전용 스키마에서 취소와 대기 상태 갱신 후 새 예매 삽입이 CHECK 제약을 위반하게 하거나, 커밋 전에 연결을 끊는다. 별도 연결에서 A의 유효 예매 한 건, B의 1번, C의 2번을 다시 확인한다. 실패한 배정은 알림 조회 대상이 아니다. 재현 코드는 TEST-04와 TEST-12에 있다.

### SC-06 · 본인 권한과 알림 읽음 범위 (예외 포함)

**REQ-09, 10**　다른 관객이 B의 예매 번호로 취소를 요청해도 B의 예매는 그대로 남는다. 관객의 관리자 접근은 403, 요청 토큰이 없는 변경은 400으로 거절한다. B가 알림을 연 뒤 다른 좌석도 배정되면 기존 팝업의 예매 번호만 읽음으로 바뀐다. 다른 사용자, 이미 읽은 예매, 취소된 예매는 변경하지 않는다.

### SC-07 · 운영 통계와 시연 회차 보충

**REQ-01, 08, 11**　관리자는 공연 시작일과 장르를 기준으로 회차별 정원, 확정, 잔여, 대기, 누적 발급·취소·자동 배정 건수를 비교한다. A가 취소하고 B가 배정된 좌석은 발급 2건, 취소 1건, 자동 배정 1건, 유효 예매 1건이다. 회차 시작 이후에도 이력은 남고 현재 대기 수는 0이 된다. 기본 작품의 마지막 회차가 끝나면 관리자가 다음 7일에 걸쳐 작품별로 한 회차씩 추가할 수 있다. 이전 회차와 예매 이력은 남는다.

## 3. 취소와 자동 배정의 시퀀스

[인쇄용 시퀀스 다이어그램](sequence.pdf)

```mermaid
sequenceDiagram
    actor A as 취소 관객 A
    participant App as Flask
    participant DB as PostgreSQL
    actor B as 첫 대기자 B
    A->>App: 본인 예매 취소 요청
    App->>App: 세션과 역할 및 CSRF 토큰 확인
    App->>DB: BEGIN, 회차 행 잠금 QRY-06
    App->>DB: 시작 전인지 확인 QRY-23
    App->>DB: 본인 유효 예매 취소 QRY-12
    DB-->>App: 좌석 코드 반환
    App->>DB: 가장 이른 유효 대기 조회 QRY-13
    alt 대기자 B가 있음
        App->>DB: B의 대기를 ASSIGNED로 변경 QRY-14
        App->>DB: B의 WAITLIST 예매 삽입 QRY-09
    else 대기자 없음
        Note over App,DB: 취소만 반영해 좌석을 다시 공개
    end
    alt 정상 처리
        App->>DB: COMMIT
        App-->>A: 취소 결과
        opt B에게 배정한 경우
            B->>App: 로그인 또는 활성 화면에서 조회
            App->>DB: 본인 미확인 배정 조회 QRY-19
            App-->>B: 자동 배정 팝업
            B->>App: 표시된 예매 확인
            App->>DB: 본인 예매 읽음 기록 QRY-20
        end
    else 커밋 전 제약 위반
        App->>DB: ROLLBACK
        App-->>A: 오류 안내와 기존 내역 유지
    end
```

회차가 이미 시작됐거나 취소 대상이 없으면 해당 단계에서 즉시 중단한다. 연결이 커밋 전에 끊기면 DB가 미완료 트랜잭션을 취소한다. 커밋 직후 응답을 잃은 경우에는 내역을 먼저 확인한다. 이미 취소한 번호로 다시 요청해도 두 번째 배정은 일어나지 않는다.

## 4. 업무 규칙과 관계 구조

1. 작품 한 개에는 여러 회차를 열 수 있다. 같은 작품의 같은 시작 시각은 하나만 허용한다. 신규 작품은 같은 장르 안에서 제목 양끝 공백과 대소문자 차이를 무시하고 중복을 검사한다.
2. 회차 안에서 좌석 코드는 유일하다. A-01이 다른 회차에도 존재할 수 있으므로 두 열을 함께 참조한다.
3. 한 좌석에는 취소하지 않은 예매를 한 건만 둔다. 같은 관객은 한 회차에서 예매 또는 대기 중 하나만 유지할 수 있다.
4. 이미 예매된 좌석에만 대기한다. 접수 순서는 회차 잠금 아래 발급한 `wait_id` 순이다. 철회한 사람의 번호를 재사용하지 않는다.
5. 대기 순번은 같은 회차와 좌석에서 대기 중인 행만 대상으로 계산한다. 취소표는 그 좌석의 첫 대기자에게만 넘어간다.
6. 회차 시작 시점에 예매·대기·변경·취소를 마감한다. 별도 결제나 수령 유예 단계는 없다. 배정되는 순간 예매가 확정된다.
7. 변경은 로그인한 계정의 역할과 소유권을 확인한다. 알림 확인은 예매 상태와 별개이며 팝업을 닫아도 예매는 유지된다.

### 데이터 사전

[실제 DDL](../sql/schema.sql)과 동일한 여섯 테이블이다. 필수 열에는 NULL을 허용하지 않는다. 자동 번호는 `GENERATED ALWAYS AS IDENTITY`를 뜻한다. 기본값 ‘직접’은 호출자가 값을 제공한다는 뜻이다.

| 테이블 | 속성 | 자료형 | 키·제약 | NULL | 기본값 | 의미 |
|---|---|---|---|---|---|---|
| app_user | user_id | bigint | PK | 불가 | 자동 번호 | 사용자 번호 |
| app_user | login_name | text | UNIQUE, 공백만 입력 불가 | 불가 | 직접 | 로그인 ID |
| app_user | password_hash | text | 필수 | 불가 | 직접 | 웹 비밀번호 검증용 해시 |
| app_user | role | text | ADMIN / VIEWER | 불가 | 직접 | 관리 또는 관람 권한 |
| concert | concert_id | bigint | PK | 불가 | 자동 번호 | 작품 번호 |
| concert | title | text | 공백만 입력 불가 | 불가 | 직접 | 작품 제목 |
| concert | genre | text | CHECK, 장르 7종 | 불가 | 공연 | 장르 구분 |
| performance | performance_id | bigint | PK | 불가 | 자동 번호 | 회차 번호 |
| performance | concert_id | bigint | FK → concert, UQ ① | 불가 | 직접 | 회차의 작품 |
| performance | starts_at | timestamptz | UQ ① | 불가 | 직접 | 공연 시작 시각 |
| seat | performance_id | bigint | 복합 PK, FK → performance | 불가 | 직접 | 좌석이 속한 회차 |
| seat | seat_code | text | 복합 PK, 형식 CHECK | 불가 | 직접 | A-01 등 좌석 코드 |
| booking | booking_id | bigint | PK | 불가 | 자동 번호 | 발급한 예매 번호 |
| booking | user_id | bigint | FK → app_user | 불가 | 직접 | 예매자 |
| booking | performance_id | bigint | 복합 FK ② | 불가 | 직접 | 예매한 회차 |
| booking | seat_code | text | 복합 FK ② | 불가 | 직접 | 예매한 좌석 |
| booking | source | text | DIRECT / WAITLIST | 불가 | 직접 | 발급 경로 |
| booking | cancelled_at | timestamptz | 선택 | 허용 | NULL | 취소 시각 |
| booking | assignment_seen_at | timestamptz | 선택 | 허용 | NULL | 자동 배정 알림 확인 시각 |
| wait_entry | wait_id | bigint | PK | 불가 | 자동 번호 | 대기 접수 번호 |
| wait_entry | user_id | bigint | FK → app_user | 불가 | 직접 | 대기자 |
| wait_entry | performance_id | bigint | 복합 FK ③ | 불가 | 직접 | 대기 회차 |
| wait_entry | seat_code | text | 복합 FK ③ | 불가 | 직접 | 대기 좌석 |
| wait_entry | state | text | WAITING / ASSIGNED / CANCELLED | 불가 | 직접 | 대기·배정·철회 상태 |

①은 `(concert_id, starts_at)` 유일 제약이다. ②와 ③은 각각 `(performance_id, seat_code)` 한 쌍으로 `seat`를 참조한다. 장르는 뮤지컬, 영화, 콘서트, 클래식, 연극, 무용, 공연이다. 좌석 코드의 DB 검사식은 `^[A-Z][A-Z0-9]*-[0-9]{2,3}$`이며 앱에서 코드 길이를 24자, 회차당 등록 좌석을 1~500개로 제한한다.

### 관계 차수와 정규화

작품에서 회차로, 회차에서 좌석으로, 좌석과 사용자 각각에서 예매와 대기로 연결되는 총 6개 관계는 모두 1 대 0..N이다. DDL에서 각 자식 행은 부모 한 건을 반드시 참조하며 부모 쪽에는 자식이 없을 수도 있다. 앱에서는 회차를 개설할 때 좌석도 함께 저장한다.

| 릴레이션 | 함수 종속성 또는 후보 키 |
|---|---|
| app_user | user_id 또는 login_name이 나머지 속성을 결정한다. |
| concert | concert_id → title, genre |
| performance | performance_id → concert_id, starts_at. 두 열의 조합도 회차를 결정한다. |
| seat | (performance_id, seat_code) 전체가 키이며 비키 속성이 없다. |
| booking | booking_id → user_id, performance_id, seat_code, source, cancelled_at, assignment_seen_at |
| wait_entry | wait_id → user_id, performance_id, seat_code, state |

각 속성은 한 값을 저장하고, 복합 키 일부에만 종속되는 비키 속성이 없다. 예매에 사용자명이나 작품명, 시작 시각을 복사하지 않아 비키 속성을 통한 이행 종속을 제거했다. 이 함수 종속성에서 3NF를 만족한다. 이미 취소된 여러 예매 이력이 같은 좌석을 참조할 수 있으므로 좌석 자체는 전체 예매 테이블의 후보 키가 아니다.

## 5. 트랜잭션과 동시성

| 처리 | 트랜잭션 내 주요 SQL 순서 | 보장할 결과 |
|---|---|---|
| 작품·회차 생성 | QRY-21 → 01(신규만) → 02 → 03 | 좌석 일부만 저장된 회차를 남기지 않는다. |
| 예매·대기 | QRY-06 → 23 → 07 → 08 → 09 또는 10 | 잠금 대기 중 바뀐 시각·사용자 활동·좌석을 재검사한다. |
| 대기 변경 | QRY-06 → 23 → 11 → 08 → 10 | 잘못된 이동이면 원래 대기를 복구한다. 철회는 11에서 끝난다. |
| 취소·배정 | QRY-06 → 23 → 12 → 13 → 대기자가 있으면 14와 09 | 취소와 자동 배정을 한 번에 확정한다. |
| 마이페이지 | QRY-16 → 15 → 24 | 같은 스냅샷에서 티켓, 순번과 변경 후보를 조회한다. |
| 운영 통계 | QRY-17 → 18 | 회차별 표와 장르별 표의 기준 시점을 맞춘다. |
| 알림·보충 | QRY-20 또는 QRY-21 → 22 | 읽음은 대상 예매로 한정하고 시연 회차의 동시 보충을 막는다. |

**쓰기 격리 수준.** PostgreSQL 기본 설정인 READ COMMITTED를 기준으로 한다. 관객의 변경 요청은 `SELECT ... FOR UPDATE`로 회차 하나를 잠근다. 이후 별도 문장에서 `clock_timestamp()`로 마감 여부를 다시 확인하고 선행 커밋을 반영한 상태에서 검사한다. 좌석만 잠그면 동일인이 서로 다른 좌석에 동시에 예매와 대기를 넣는 경우를 놓칠 수 있다. 회차 단위 잠금은 이 문제를 막지만 인기 회차의 쓰기가 직렬화되는 비용이 있다.

**교착과 장애.** 한 요청이 한 회차만 선점하고 그 뒤 예매와 대기를 변경한다. 관리자 개설과 시연 보충에는 트랜잭션 범위의 자문 잠금 `8165311`을 사용한다. DB가 교착을 감지하면 트랜잭션을 롤백하고 409로 재시도를 안내한다. 애플리케이션 밖에서 직접 INSERT하는 경우 두 테이블을 통틀어 1인 1건이라는 규칙까지 자동 보장하지는 않는다.

**읽기와 SQL 바인딩.** 내역과 통계의 복수 조회는 `REPEATABLE READ, READ ONLY`를 사용한다. [업무 SQL](../src/queries.json)에서 `%s` 자리에 psycopg의 별도 인자 목록으로 값을 바인딩한다. 검색어·아이디·좌석 코드를 문자열로 이어 붙이지 않는다. 준비된 문장의 서버 측 재사용은 드라이버 설정에 따르며 모든 SQL을 수동 PREPARE한 것은 아니다.

### 인덱스와 쿼리 검증

| 인덱스 | 대상과 조건 | 목적 |
|---|---|---|
| uq_booking_seat | 회차, 좌석 · cancelled_at IS NULL | 유효 좌석 중복 방지 |
| uq_booking_user | 회차, 사용자 · cancelled_at IS NULL | 동일인 중복 예매 방지 |
| uq_wait_user | 회차, 사용자 · state = 'WAITING' | 동일인 중복 대기 방지 |
| ix_wait_fifo | 회차, 좌석, wait_id · state = 'WAITING' | QRY-13의 첫 대기자 탐색 |

홈 검색을 담당하는 `index()`(FUNC-17)는 QRY-04를 직접 실행한다. 이 질의는 CTE와 윈도 함수로 검색 조건에 맞는 작품별 첫 회차를 고른다. 홈에서는 포스터가 있는 작품을 추린 뒤 장르별로 페이지를 나눈다.

회차를 선택하면 `show()`(FUNC-14)가 `browse()`(FUNC-02)를 통해 QRY-05로 좌석도를 조회한다. QRY-05·15는 `ROW_NUMBER()`로 본인의 순번을 계산한다. QRY-17·18은 좌석, 대기와 발급 내역을 따로 집계한 후 조인해 대기자가 많아도 좌석 수가 중복되지 않는다. 장르 예매율은 확정 합계를 전체 좌석 합계로 나눈다.

TEST-11에서 대기 이력 12,001행으로 QRY-13을 실행했다. 기본 키 순서로 읽었을 때는 12,000행을 걸러내는 데 1.129 ms가 걸렸다. 부분 인덱스를 적용한 뒤에는 회차와 좌석이 Index Cond에 포함됐고 실행 시간은 0.012 ms였다. 단일 실행 결과이며 데이터 분포, 통계, 캐시에 따라 달라진다. [실행 계획 전문](verification.txt)에 측정 환경과 버퍼 정보가 있다.

## 6. 실행 환경과 역할 분담

브라우저가 Flask에 HTTP 요청을 보내면 `src/app.py`가 세션, 역할과 입력을 확인한다. `src/service.py`가 트랜잭션을 열고 psycopg를 통해 PostgreSQL 16에 질의한다. 결과는 Jinja 템플릿과 JavaScript로 보여 준다. 기준 환경은 Python 3.12, Flask 3.1.3, psycopg 3.3.9, 한국 표준시다.

- 학교 시연은 `school.cmd`로 본인 DB의 `seatrelay` 스키마에 연결한다. 새 DB를 만들지 않는다. 직접 접속보다 SSH 터널을 권장한다. 서버 내부의 DB 주소는 `127.0.0.1:5433`이다. 학교 서버에서 실행할 때 웹 포트는 60000~60999 중 하나를 쓴다. PC의 학교 모드 웹 주소는 `127.0.0.1:5058`이다.
- 개인 연습은 `start.cmd`, 검증은 `verify.cmd`를 사용한다. 최초 구성은 `sql/schema.sql` → `sql/seed.sql` → `sql/catalog.sql` 순서다. 기존 앱의 읽음 열을 추가할 때는 `sql/migrate_notifications.sql`을 사용한다.
- 한 프로세스의 앱 연결은 최대 4개이며 요청 종료 시 닫는다. 실습용 가상 계정만 사용한다. 학교 계정 비밀번호는 실행 시 입력하며 코드와 제출물에 기록하지 않는다.
- 명세서에서 Requirement → Feature → Function → Query 순으로 구현을 추적하고, Test의 요구사항 ID로 검증 결과를 역추적한다. 예를 들어 REQ-06 → FEAT-06 → FUNC-06 → QRY-12·13·14·09의 정상·실패·중복 취소는 TEST-03·04·12·30에서 확인한다.

| 팀원 | 수행 범위 |
|---|---|
| SeatRelay (1인) | 요구사항과 시나리오 정의, 관계형 스키마·인덱스 설계, SQL과 웹 기능 구현, 동시성·장애 검증, 명세서와 시연 준비 |

구현 및 문서 정리에 생성형 AI를 활용했다. 검증 결과는 함께 제공한 실행 기록을 기준으로 작성했다.
