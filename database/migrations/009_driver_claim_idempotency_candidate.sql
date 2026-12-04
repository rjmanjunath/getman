-- GETMAN V1 - Driver claim idempotency candidate
-- OFFLINE ONLY. EXECUTION NOT AUTHORIZED.
-- Requires migrations 007 and 008.
-- Insert receipt in the same transaction as assignment.
-- No receipt survives a rolled-back claim.
-- Never delete receipts during driver cancellation.
-- Replay requires current authenticated authority.
-- Repository must verify actor/worker identity.
-- Request IDs must use canonical printable ASCII.
-- Fingerprints must use lowercase hexadecimal SHA256.
-- All timestamps are UTC.

ALTER TABLE task_offers
    ADD UNIQUE KEY uq_offer_claim_receipt_identity
    (id, task_id, driver_worker_id, offer_generation);

CREATE TABLE driver_claim_receipts (
    actor_user_id BIGINT UNSIGNED NOT NULL,
    request_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    operation ENUM('GAS_TASK_CLAIM') NOT NULL,
    fingerprint CHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    task_id BIGINT UNSIGNED NOT NULL,
    driver_worker_id BIGINT UNSIGNED NOT NULL,
    offer_id BIGINT UNSIGNED NOT NULL,
    offer_generation BIGINT UNSIGNED NOT NULL,
    assignment_id BIGINT UNSIGNED NOT NULL,
    status ENUM('COMMITTED') NOT NULL,
    committed_at DATETIME(6) NOT NULL,

    PRIMARY KEY (actor_user_id, request_id),

    UNIQUE KEY uq_claim_receipt_assignment (assignment_id),
    UNIQUE KEY uq_claim_receipt_offer (offer_id),

    CONSTRAINT fk_claim_receipt_actor
        FOREIGN KEY (actor_user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT fk_claim_receipt_assignment
        FOREIGN KEY (assignment_id, task_id, driver_worker_id)
        REFERENCES task_assignments(id, task_id, worker_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT fk_claim_receipt_offer
        FOREIGN KEY
        (offer_id, task_id, driver_worker_id, offer_generation)
        REFERENCES task_offers
        (id, task_id, driver_worker_id, offer_generation)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT chk_claim_receipt_request
        CHECK (CHAR_LENGTH(request_id) BETWEEN 1 AND 128),

    CONSTRAINT chk_claim_receipt_operation
        CHECK (operation = 'GAS_TASK_CLAIM'),

    CONSTRAINT chk_claim_receipt_status
        CHECK (status = 'COMMITTED')
) ENGINE=InnoDB;

-- No pending or failed receipts are persisted.
-- Receipt insertion and assignment must commit atomically.
-- committed_at is the transaction's recorded claim time,
-- not independent proof of the database commit instant.
-- Unknown commit outcomes require receipt reconciliation.
-- Missing-row locking and duplicate-key races require
-- transaction-level verification before deployment.
-- MySQL compatibility and implicit FK locks remain untested.
-- PRODUCTION DEPLOYMENT: HOLD.
