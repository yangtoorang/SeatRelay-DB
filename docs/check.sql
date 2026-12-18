-- 학교 DB의 본인 seatrelay 스키마 전용. 모든 문장은 읽기 전용이다.
-- 1. 새로 등록한 최근 10개 회차의 좌석과 현재 예매자, 대기열을 확인한다.
-- 예시: A-01에서 A가 취소하면 예매자는 guest_b, 대기는 guest_c 한 명이다.
WITH recent AS (
    SELECT p.performance_id, c.title, p.starts_at
    FROM seatrelay.performance p
    JOIN seatrelay.concert c USING (concert_id)
    ORDER BY p.performance_id DESC
    LIMIT 10
), line AS (
    SELECT w.performance_id, w.seat_code,
           string_agg(u.login_name, ' → ' ORDER BY w.wait_id) AS waiting_order
    FROM seatrelay.wait_entry w
    JOIN recent r USING (performance_id)
    JOIN seatrelay.app_user u USING (user_id)
    WHERE w.state = 'WAITING' AND r.starts_at > CURRENT_TIMESTAMP
    GROUP BY w.performance_id, w.seat_code
)
SELECT r.performance_id, r.title, r.starts_at AT TIME ZONE 'Asia/Seoul' AS starts_kst,
       s.seat_code, u.login_name AS holder, b.source, l.waiting_order,
       CASE WHEN b.source = 'WAITLIST' THEN b.assignment_seen_at IS NOT NULL END AS seen
FROM recent r
JOIN seatrelay.seat s USING (performance_id)
LEFT JOIN seatrelay.booking b ON b.performance_id = s.performance_id
    AND b.seat_code = s.seat_code AND b.cancelled_at IS NULL
LEFT JOIN seatrelay.app_user u ON u.user_id = b.user_id
LEFT JOIN line l ON l.performance_id = s.performance_id AND l.seat_code = s.seat_code
ORDER BY r.performance_id DESC, s.seat_code;

-- 2. 같은 회차와 좌석에 유효 예매가 두 개 이상이면 출력한다. 정상은 0행이다.
SELECT performance_id, seat_code, count(*) AS active_bookings
FROM seatrelay.booking
WHERE cancelled_at IS NULL
GROUP BY performance_id, seat_code
HAVING count(*) > 1;

-- 3. 예매와 대기를 합쳐 1인 1건을 위반한 회차를 찾는다. 정상은 0행이다.
WITH activity AS (
    SELECT performance_id, user_id FROM seatrelay.booking WHERE cancelled_at IS NULL
    UNION ALL
    SELECT performance_id, user_id FROM seatrelay.wait_entry WHERE state = 'WAITING'
)
SELECT performance_id, user_id, count(*) AS active_actions
FROM activity
GROUP BY performance_id, user_id
HAVING count(*) > 1;

-- 4. 예매자 없이 대기만 남아 있는 미래 좌석을 찾는다. 정상은 0행이다.
SELECT DISTINCT w.performance_id, w.seat_code
FROM seatrelay.wait_entry w
JOIN seatrelay.performance p USING (performance_id)
WHERE w.state = 'WAITING' AND p.starts_at > CURRENT_TIMESTAMP
  AND NOT EXISTS (
      SELECT 1 FROM seatrelay.booking b
      WHERE b.performance_id = w.performance_id AND b.seat_code = w.seat_code
        AND b.cancelled_at IS NULL
  );
