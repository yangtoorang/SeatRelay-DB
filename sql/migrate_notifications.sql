-- 기존 예매/대기 기록은 유지한다. 도입 전에 확정된 유효 대기표도 한 번 안내한다.
DO $upgrade$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = 'booking'::regclass
          AND attname = 'assignment_seen_at' AND NOT attisdropped
    ) THEN
        ALTER TABLE booking ADD COLUMN IF NOT EXISTS assignment_seen_at timestamptz;
    END IF;
END
$upgrade$;
