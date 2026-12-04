-- GETMAN V1 / MySQL 8.0.16+ / InnoDB
-- DRAFT ONLY - DO NOT EXECUTE
-- PRODUCTION DEPLOYMENT: HOLD
-- Requires reviewed migrations 001 through 007.
-- EMPTY BASELINE ONLY: populated tables require separate verified backfill.
CREATE TABLE task_offer_generations (
    task_id BIGINT UNSIGNED NOT NULL,
    offer_generation BIGINT UNSIGNED NOT NULL,
    status ENUM('OPEN','CLOSED') NOT NULL,
    created_at DATETIME(6) NOT NULL,
    closed_at DATETIME(6) NULL,
    open_task_id BIGINT UNSIGNED GENERATED ALWAYS AS (
        CASE WHEN status = 'OPEN' THEN task_id ELSE NULL END
    ) STORED,
    PRIMARY KEY (task_id, offer_generation),
    UNIQUE KEY uq_open_offer_generation (open_task_id),
    FOREIGN KEY (task_id) REFERENCES tasks(id),
    CHECK (status IN ('OPEN','CLOSED')),
    CHECK ((status = 'OPEN' AND closed_at IS NULL) OR
        (status = 'CLOSED' AND closed_at IS NOT NULL AND closed_at >= created_at))
) ENGINE=InnoDB;

ALTER TABLE task_offers
    ADD COLUMN offer_generation BIGINT UNSIGNED NOT NULL,
    ADD UNIQUE KEY uq_task_generation_driver (task_id, offer_generation, driver_worker_id),
    ADD CONSTRAINT fk_offer_generation FOREIGN KEY (task_id, offer_generation)
        REFERENCES task_offer_generations(task_id, offer_generation),
    DROP INDEX uq_task_driver_offer;

ALTER TABLE task_reassignment_authorizations
    ADD CONSTRAINT fk_reassignment_generation FOREIGN KEY (task_id, offer_generation)
        REFERENCES task_offer_generations(task_id, offer_generation);

-- SERVICE CONTRACT
-- Initial generation may be zero; renewed authorization must be positive.
-- Lock task before allocating monotonically increasing generation; reject overflow.
-- Close previous generation and revoke pending offers atomically.
-- Never delete historical offers or reopen closed generations.
-- Driver cancellation closes generation; no immediate fresh offers.
-- Renewed authorization creates fresh generation and grant atomically.
-- Verify latest cancellation, actor authority and winning vendor.
-- Previously cancelled driver requires applicable active unexpired grant.
-- Other eligible drivers do not require a personal reassignment grant.
-- If another eligible driver wins, supersede unused grant.
-- Claims require exact task, driver, offer and generation identity.
-- Reject stale generation, expired offer and ineligible worker.
-- Close generation on successful claim and revoke competing offers.
-- Preserve original task ID, tracking ID and cancellation history.
-- Idempotent renewal replay must not allocate another generation.
-- Persist audit and notification outbox atomically with state changes.
-- Missing generation or ambiguous historical data fails closed.
-- Use UTC transaction timestamps.
-- Schema does not enforce monotonicity, lifecycle or actor authority.
-- No DML or automatic historical conflict resolution included.
-- Verify FK/index compatibility, implicit locks and DDL recovery.
-- Reconcile generation lock rank before repository integration.
-- EXECUTION: NOT AUTHORIZED.
