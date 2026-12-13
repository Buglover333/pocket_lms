-- Rollback for migration 004_submissions_unique_attempt.sql.

DROP INDEX IF EXISTS uq_submissions_user_attempt;
