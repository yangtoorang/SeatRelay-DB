-- 2026-12-13 국내 상영작과 공연작. 회차, 시간, 좌석은 시연용.
-- https://matine.day/boxoffice/
-- https://festival.ttpk.co.kr/performances/month/2026-12/seoul/musical
-- 한 트랜잭션에서 실행한다. 새로 만든 작품에만 세 회차를 추가한다.
SELECT pg_advisory_xact_lock(8165310);
WITH titles (n, film, musical) AS (
    VALUES
    (0,'폭설','두 도시 이야기'),
    (1,'극장판 짱구는 못말려: 기기괴괴! 나의 요괴 바캉스','미세스 다웃파이어'),
    (2,'헝거게임 50번째 추첨의 날','아가사'),
    (3,'듄: 파트 2','렛미플라이'),
    (4,'오늘 밤, 세계에서 이 사랑이 사라진다 해도','로미오와 줄리엣'),
    (5,'헥스: 마녀왕국','닥터 두리틀'),
    (6,'극장판 치이카와: 인어 섬의 비밀','풍월주'),
    (7,'유 캔 씨 에브리씽','오즈의 크리스마스'),
    (8,'오디세이','피장파장의 오류'),
    (9,'프로젝트 헤일메리','수레바퀴 아래서'),
    (10,'이터널 선샤인','아리랑'),
    (11,'룩백','윌리엄과 윌리엄의 윌리엄들')
), catalog AS (
    SELECT n, film AS title, '영화' AS genre, 0 AS slot FROM titles
    UNION ALL
    SELECT n, musical, '뮤지컬', 1 FROM titles
    UNION ALL
    SELECT 0, '페퍼톤스 콘서트 OVERDRIVE', '콘서트', 0
    UNION ALL
    SELECT 1, '옥상달빛 연말 콘서트 수고했어 올해도', '콘서트', 1
    UNION ALL
    SELECT 2, '정승환 10주년 콘서트 발라드 좋아하세요?', '콘서트', 0
    UNION ALL
    SELECT 3, '홍이삭 소극장 콘서트 결', '콘서트', 1
    UNION ALL
    SELECT 4, '이승환 콘서트 Back To Basics', '콘서트', 0
    UNION ALL
    SELECT 5, 'GUMMY Tour Concert LOVE', '콘서트', 1
    UNION ALL
    SELECT 0, '한스 짐머 영화음악 콘서트', '클래식', 0
    UNION ALL
    SELECT 1, '나 홀로 집에 인 콘서트', '클래식', 1
    UNION ALL
    SELECT 2, '살롱 오페라 사랑의 묘약', '클래식', 0
    UNION ALL
    SELECT 3, '처음 만나는 클래식 크리스마스의 추억', '클래식', 1
    UNION ALL
    SELECT 4, '쇼팽으로 만나는 겨울왕국', '클래식', 0
    UNION ALL
    SELECT 5, 'MU&A 주간 클래식', '클래식', 1
    UNION ALL
    SELECT 0, '러브레터', '연극', 0
    UNION ALL
    SELECT 1, '망원동 브라더스', '연극', 1
    UNION ALL
    SELECT 2, '연극 식당 매일이 크리스마스', '연극', 0
    UNION ALL
    SELECT 3, '포쉬', '연극', 1
    UNION ALL
    SELECT 4, '더 라스트 카고', '연극', 0
    UNION ALL
    SELECT 5, '보잉보잉', '연극', 1
    UNION ALL
    SELECT 0, '유니버설발레단 호두까기인형', '무용', 0
    UNION ALL
    SELECT 1, '서울시무용단 늪 & 스노우 볼링', '무용', 1
    UNION ALL
    SELECT 2, '제이라이크댄스 ODYSSEY', '무용', 0
    UNION ALL
    SELECT 3, '호두까기 인형 파도 위의 클라라', '무용', 1
    UNION ALL
    SELECT 4, '김시원 FIGHT CLUB', '무용', 0
    UNION ALL
    SELECT 5, '호두까기 인형 성남', '무용', 1
), added AS (
    INSERT INTO concert(title,genre)
    SELECT title,genre FROM catalog a
    WHERE NOT EXISTS (SELECT 1 FROM concert c WHERE c.title = a.title AND c.genre = a.genre)
    RETURNING concert_id, title, genre
), performances AS (
    INSERT INTO performance(concert_id, starts_at)
    SELECT concert_id, (((now() AT TIME ZONE 'Asia/Seoul')::date
        + 1 + (n % 4) + k * 4) + time '11:00'
        + ((n / 4 + k) % 3 * 3 + slot * 2) * interval '1 hour') AT TIME ZONE 'Asia/Seoul'
    FROM added JOIN catalog USING(title,genre) CROSS JOIN generate_series(0,2) k
    RETURNING performance_id
)
INSERT INTO seat(performance_id,seat_code)
SELECT performance_id, r || '-' || lpad(i::text,2,'0')
FROM performances CROSS JOIN unnest(ARRAY['A','B','C','D','E','F']) r
CROSS JOIN generate_series(1,8) i;
