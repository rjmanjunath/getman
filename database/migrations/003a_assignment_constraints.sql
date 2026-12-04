-- GETMAN V1
-- Migration 003a: Active assignment constraints
-- MySQL 8.0 / InnoDB
-- DRAFT ONLY - DO NOT EXECUTE
-- Requires Migration 003.

-- Prevent a worker from having more than one ACTIVE assignment.
-- Historical REVOKED and COMPLETED assignments remain permitted.
-- MySQL UNIQUE indexes allow multiple NULL values.

ALTER TABLE task_assignments
    ADD COLUMN active_worker_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN status = 'ACTIVE' THEN worker_id
                ELSE NULL
            END
        ) STORED,
    ADD UNIQUE KEY uq_active_worker_assignment
        (active_worker_id);

-- Ensure that an assignment has a valid ending timestamp
-- when it is no longer active.

ALTER TABLE task_assignments
    ADD CONSTRAINT chk_assignment_end_time
        CHECK (
            (status = 'ACTIVE' AND ended_at IS NULL)
            OR
            (status <> 'ACTIVE' AND ended_at IS NOT NULL)
        );
