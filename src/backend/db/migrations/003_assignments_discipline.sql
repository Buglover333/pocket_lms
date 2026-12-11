-- Migration 003: Bind assignments directly to disciplines, make lesson_id optional (ON DELETE SET NULL),
-- add indexes on (discipline_id) and (discipline_id, due_date), and enforce lesson/discipline consistency.
-- Idempotent and transactional.

ALTER TABLE assignments
    ADD COLUMN IF NOT EXISTS discipline_id UUID;

UPDATE assignments a
SET discipline_id = l.discipline_id
FROM lessons l
WHERE a.lesson_id = l.id
  AND a.discipline_id IS NULL;

DO $$
DECLARE
    v_conname TEXT;
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_attribute a
          ON a.attrelid = c.conrelid
         AND a.attnum = ANY (c.conkey)
        WHERE c.conrelid = 'assignments'::regclass
          AND c.contype = 'f'
          AND c.confrelid = 'disciplines'::regclass
          AND a.attname = 'discipline_id'
    ) THEN
        ALTER TABLE assignments
            ADD CONSTRAINT fk_assignments_discipline
            FOREIGN KEY (discipline_id) REFERENCES disciplines(id) ON DELETE CASCADE;
    END IF;

    -- Replace any lesson_id foreign key that is not ON DELETE SET NULL ('n').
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
          AND c.confdeltype <> 'n'
    LOOP
        EXECUTE format('ALTER TABLE assignments DROP CONSTRAINT %I', v_conname);
    END LOOP;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_attribute a
          ON a.attrelid = c.conrelid
         AND a.attnum = ANY (c.conkey)
        WHERE c.conrelid = 'assignments'::regclass
          AND c.contype = 'f'
          AND c.confrelid = 'lessons'::regclass
          AND a.attname = 'lesson_id'
          AND c.confdeltype = 'n'
    ) THEN
        ALTER TABLE assignments
            ADD CONSTRAINT fk_assignments_lesson
            FOREIGN KEY (lesson_id) REFERENCES lessons(id) ON DELETE SET NULL;
    END IF;

    -- Ensure max_score > 0 check constraint exists.
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        WHERE c.conrelid = 'assignments'::regclass
          AND c.contype = 'c'
          AND pg_get_constraintdef(c.oid) ILIKE '%max_score > 0%'
    ) THEN
        ALTER TABLE assignments
            ADD CONSTRAINT chk_assignments_max_score_positive
            CHECK (max_score > 0);
    END IF;
END $$;

ALTER TABLE assignments
    ALTER COLUMN discipline_id SET NOT NULL;

ALTER TABLE assignments
    ALTER COLUMN lesson_id DROP NOT NULL;

ALTER TABLE assignments
    ALTER COLUMN max_score SET DEFAULT 100;

ALTER TABLE assignments
    ALTER COLUMN max_score SET NOT NULL;

CREATE INDEX IF NOT EXISTS idx_assignments_discipline
    ON assignments (discipline_id);

CREATE INDEX IF NOT EXISTS idx_assignments_discipline_due_date
    ON assignments (discipline_id, due_date);

CREATE OR REPLACE FUNCTION sync_and_validate_assignment_discipline()
RETURNS TRIGGER AS $$
DECLARE
    v_lesson_discipline_id UUID;
BEGIN
    IF NEW.lesson_id IS NOT NULL THEN
        SELECT discipline_id
        INTO v_lesson_discipline_id
        FROM lessons
        WHERE id = NEW.lesson_id;

        IF v_lesson_discipline_id IS NOT NULL THEN
            IF NEW.discipline_id IS NULL THEN
                NEW.discipline_id := v_lesson_discipline_id;
            ELSIF NEW.discipline_id <> v_lesson_discipline_id THEN
                RAISE EXCEPTION 'Lesson % belongs to discipline %, not %',
                    NEW.lesson_id, v_lesson_discipline_id, NEW.discipline_id
                    USING ERRCODE = 'check_violation';
            END IF;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_assignments_sync_discipline ON assignments;
CREATE TRIGGER trg_assignments_sync_discipline
    BEFORE INSERT OR UPDATE OF discipline_id, lesson_id ON assignments
    FOR EACH ROW
    EXECUTE FUNCTION sync_and_validate_assignment_discipline();
