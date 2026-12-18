-- 기존 DB만 변환. 트랜잭션 단위 실행, 재실행 시 기존 장르는 유지.
SELECT pg_advisory_xact_lock(8165310);
DO $migration$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid='concert'::regclass
                   AND attname='genre' AND NOT attisdropped) THEN
        ALTER TABLE concert ADD COLUMN genre text NOT NULL DEFAULT '공연' CHECK (genre IN ('뮤지컬','영화','콘서트','클래식','연극','무용','공연'));
        UPDATE concert
        SET genre = split_part(substr(title,2),']',1),
            title = substr(title, strpos(title,'] ')+2)
        WHERE title ~ '^[[](뮤지컬|영화|콘서트|클래식|연극|무용|공연)[]] .+';
        UPDATE concert SET genre='콘서트' WHERE title='겨울 소극장 라이브' AND genre='공연';
    END IF;
END
$migration$;
