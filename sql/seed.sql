INSERT INTO app_user(login_name,password_hash,role) VALUES
('admin','pbkdf2:sha256:600000$3d6191ea896a1c352f8861fe$de6139e11f47286fac75f95c2b0c59787fb1107610a3e12e54984330d35cf03b','ADMIN'),
('guest_a','pbkdf2:sha256:600000$540c2928d4a793fb7185a63b$b13fcf5f4c77ceb7750927545758b1bb17a694dffba1455f98b3ead9538afea3','VIEWER'),
('guest_b','pbkdf2:sha256:600000$d7b28acf2da582eb38f56720$df79451fc0d5a10b4c66d06548c6b0dc427c2c855a66bdb1e2f8bfca050c6e55','VIEWER'),
('guest_c','pbkdf2:sha256:600000$41ca04bfe75dbc78e505e7f6$73248177bd0a07acf20fb5ec197fb5af3cdf9df4b05f1a2358501617c5320d0e','VIEWER'),
('guest_d','pbkdf2:sha256:600000$05ce4acb2b476c99afda2d52$c280e619cdc1249e98bf9f4a7ed11e29e23c93dabdf9d060ddf7dcbe1986078f','VIEWER');
WITH c AS (
    INSERT INTO concert(title,genre) VALUES ('겨울 소극장 라이브','콘서트') RETURNING concert_id
), p AS (
    INSERT INTO performance(concert_id,starts_at)
    SELECT concert_id, ((now() AT TIME ZONE 'Asia/Seoul')::date + 7 + time '19:00') AT TIME ZONE 'Asia/Seoul' FROM c
    RETURNING performance_id
)
INSERT INTO seat(performance_id,seat_code)
SELECT performance_id, row_label || '-' || lpad(n::text,2,'0')
FROM p CROSS JOIN unnest(ARRAY['A','B','C','D']) row_label CROSS JOIN generate_series(1,8) n;
