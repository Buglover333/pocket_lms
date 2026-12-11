-- Migration 004: Protect against concurrent duplicate submission attempts per user/assignment.
-- Idempotent and transactional.

CREATE UNIQUE INDEX IF NOT EXISTS uq_submissions_user_attempt
    ON submissions (assignment_id, submitted_by, attempt_number);
