CREATE TABLE app_user (
    user_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    login_name text NOT NULL UNIQUE CHECK (btrim(login_name) <> ''),
    password_hash text NOT NULL,
    role text NOT NULL CHECK (role IN ('ADMIN','VIEWER'))
);
CREATE TABLE concert (
    concert_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title text NOT NULL CHECK (btrim(title) <> ''),
    genre text NOT NULL DEFAULT '공연' CHECK (genre IN ('뮤지컬','영화','콘서트','클래식','연극','무용','공연'))
);
CREATE TABLE performance (
    performance_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    concert_id bigint NOT NULL REFERENCES concert,
    starts_at timestamptz NOT NULL,
    UNIQUE (concert_id, starts_at)
);
CREATE TABLE seat (
    performance_id bigint NOT NULL REFERENCES performance,
    seat_code text NOT NULL CHECK (seat_code ~ '^[A-Z][A-Z0-9]*-[0-9]{2,3}$'),
    PRIMARY KEY (performance_id, seat_code)
);
CREATE TABLE booking (
    booking_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES app_user,
    performance_id bigint NOT NULL,
    seat_code text NOT NULL,
    source text NOT NULL CHECK (source IN ('DIRECT','WAITLIST')),
    cancelled_at timestamptz,
    assignment_seen_at timestamptz,
    FOREIGN KEY (performance_id,seat_code) REFERENCES seat
);
CREATE TABLE wait_entry (
    wait_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES app_user,
    performance_id bigint NOT NULL,
    seat_code text NOT NULL,
    state text NOT NULL CHECK (state IN ('WAITING','ASSIGNED','CANCELLED')),
    FOREIGN KEY (performance_id,seat_code) REFERENCES seat
);
-- 취소 이력은 남기되, 한 좌석에는 유효한 예매 한 건만 허용한다.
CREATE UNIQUE INDEX uq_booking_seat ON booking(performance_id,seat_code) WHERE cancelled_at IS NULL;
CREATE UNIQUE INDEX uq_booking_user ON booking(performance_id,user_id) WHERE cancelled_at IS NULL;
CREATE UNIQUE INDEX uq_wait_user ON wait_entry(performance_id,user_id) WHERE state='WAITING';
-- QRY-13은 해당 회차와 좌석에서 대기 중인 사람을 접수 순으로 찾는다.
CREATE INDEX ix_wait_fifo ON wait_entry(performance_id,seat_code,wait_id) WHERE state='WAITING';
