-- Переписка доступна ещё до первой сдачи и сохраняется при замене файла.
CREATE TABLE IF NOT EXISTS assignment_comments (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assignment_id UUID NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    author_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    request_id UUID NOT NULL,
    body TEXT NOT NULL CHECK (char_length(btrim(body)) BETWEEN 1 AND 4000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (assignment_id, student_id, author_id, request_id)
);
CREATE INDEX IF NOT EXISTS assignment_comments_thread
    ON assignment_comments (assignment_id, student_id, id);
