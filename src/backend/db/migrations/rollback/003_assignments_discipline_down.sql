-- Rollback for migration 003_assignments_discipline.sql.
-- Precondition: assignments with lesson_id IS NULL cannot satisfy NOT NULL on lesson_id
-- and will be removed if present.

DROP TRIGGER IF EXISTS trg_assignments_sync_discipline ON assignments;
DROP FUNCTION IF EXISTS sync_and_validate_assignment_discipline();

DROP INDEX IF EXISTS idx_assignments_discipline_due_date;
DROP INDEX IF EXISTS idx_assignments_discipline;

DELETE FROM assignments WHERE lesson_id IS NULL;

DO $$
DECLARE
    v_conname TEXT;
BEGIN
    FOR v_conname IN
        SELECT c.conname
        FROM pg_constraint c
        JOIN pg_attribute a
          ON a.attrelid = c.conrelid
         AND a.attnum = ANY (c.conkey)
        WHERE c.conrelid = 'assignments'::regclass
          AND c.contype = 'f'
          AND c.confrelid = 'lessons'::regclass
          AND a.attname = 'lesson_id'
    LOOP
        EXECUTE format('ALTER TABLE assignments DROP CONSTRAINT %I', v_conname);
    END LOOP;

    FOR v_conname IN
        SELECT c.conname
        FROM pg_constraint c
        JOIN pg_attribute a
          ON a.attrelid = c.conrelid
         AND a.attnum = ANY (c.conkey)
        WHERE c.conrelid = 'assignments'::regclass
          AND c.contype = 'f'
          AND c.confrelid = 'disciplines'::regclass
          AND a.attname = 'discipline_id'
    LOOP
        EXECUTE format('ALTER TABLE assignments DROP CONSTRAINT %I', v_conname);
    END LOOP;
END $$;

ALTER TABLE assignments
    ALTER COLUMN lesson_id SET NOT NULL;

ALTER TABLE assignments
    ADD CONSTRAINT assignments_lesson_id_fkey
    FOREIGN KEY (lesson_id) REFERENCES lessons(id) ON DELETE CASCADE;

ALTER TABLE assignments
    DROP COLUMN IF EXISTS discipline_id;
