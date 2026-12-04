-- GETMAN V1
-- Migration 006: Device task contention slots
-- MySQL 8.0.16+ / InnoDB
--
-- DRAFT ONLY - DO NOT EXECUTE
-- DATABASE ACCESS: NOT AUTHORIZED
-- PRODUCTION DEPLOYMENT: HOLD
--
-- Approved Option B:
-- One unresolved task per device per task type.
-- GAS_FILLING and SERVICE have independent slots.
--
-- Requires reviewed migrations 001 through 005.
-- Existing data must be audited before execution.
-- MySQL DDL is not a single rollback-safe transaction.
-- Deployment and recovery procedures remain pending.

-- Composite parent identity for device/type validation.

ALTER TABLE auctions
    ADD UNIQUE KEY uq_auction_device_type_identity (
        id,
        device_reference_id,
        auction_type
    );

-- Composite parent identity for task/auction/type validation.

ALTER TABLE tasks
    ADD UNIQUE KEY uq_task_auction_type_identity (
        id,
        auction_id,
        task_type
    );

CREATE TABLE device_task_slots (
    device_reference_id BIGINT UNSIGNED NOT NULL,

    task_type ENUM(
        'GAS_FILLING',
        'SERVICE'
    ) NOT NULL,

    reserved_task_id BIGINT UNSIGNED NULL,

    reserved_auction_id BIGINT UNSIGNED NULL,

    reserved_at DATETIME(6) NULL,

    created_at DATETIME(6) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(6),

    updated_at DATETIME(6) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (
        device_reference_id,
        task_type
    ),

    UNIQUE KEY uq_device_slot_reserved_task (
        reserved_task_id
    ),

    KEY idx_slot_auction_device_type (
        reserved_auction_id,
        device_reference_id,
        task_type
    ),

    KEY idx_slot_task_auction_type (
        reserved_task_id,
        reserved_auction_id,
        task_type
    ),

    CONSTRAINT fk_device_slot_device
        FOREIGN KEY (device_reference_id)
        REFERENCES device_references(id)
        ON DELETE RESTRICT
        ON UPDATE RESTRICT,

    CONSTRAINT fk_device_slot_auction_identity
        FOREIGN KEY (
            reserved_auction_id,
            device_reference_id,
            task_type
        )
        REFERENCES auctions (
            id,
            device_reference_id,
            auction_type
        )
        ON DELETE RESTRICT
        ON UPDATE RESTRICT,

    CONSTRAINT fk_device_slot_task_identity
        FOREIGN KEY (
            reserved_task_id,
            reserved_auction_id,
            task_type
        )
        REFERENCES tasks (
            id,
            auction_id,
            task_type
        )
        ON DELETE RESTRICT
        ON UPDATE RESTRICT,

    CONSTRAINT chk_device_slot_type
        CHECK (
            task_type IN ('GAS_FILLING', 'SERVICE')
        ),

    CONSTRAINT chk_device_slot_reservation
        CHECK (
            (
                reserved_task_id IS NULL
                AND reserved_auction_id IS NULL
                AND reserved_at IS NULL
            )
            OR
            (
                reserved_task_id IS NOT NULL
                AND reserved_auction_id IS NOT NULL
                AND reserved_at IS NOT NULL
            )
        )

) ENGINE=InnoDB;

-- TRANSACTIONAL SERVICE CONTRACT
--
-- 1. Provision exactly two permanent slots for every device.
-- 2. Provision slots atomically with new device creation.
-- 3. Missing slots must fail closed.
-- 4. Never create missing slots opportunistically during claims.
-- 5. Lock the existing device/type slot before task creation.
-- 6. Validate auction, award, vendor and task identity.
-- 7. Reserve the slot in the task creation transaction.
-- 8. A different unresolved task cannot take an occupied slot.
-- 9. Retain the slot throughout assignment and reassignment.
-- 10. Driver cancellation does not release the slot.
-- 11. REJECTED retains the slot pending lifecycle approval.
-- 12. Release only after verified terminal completion/cancellation.
-- 13. Clear reservation fields together; retain the slot row.
-- 14. Never replace or delete historical tasks.
-- 15. Preserve task IDs, public IDs and event history.
-- 16. Use UTC for persisted transaction timestamps.
--
-- REQUIRED ROLLOUT PREFLIGHT
--
-- Verify task/auction type consistency.
-- Detect multiple unresolved tasks for the same device/type.
-- Verify terminal task evidence before classifying free slots.
-- Do not automatically resolve conflicting historical tasks.
-- Verify every existing device receives both slot rows.
-- Backfill reservations under an approved write-freeze strategy.
-- Verify all unresolved tasks have exactly one matching slot.
-- Verify all occupied slots reference valid matching tasks.
-- Verify MySQL ENUM, collation and foreign-key compatibility.
-- Review implicit foreign-key and index locking.
-- Reconcile every task creation and terminal transition service.
--
-- No provisioning or backfill DML is included in this candidate.
-- Database constraints do not enforce the complete task lifecycle.
-- Transactional service enforcement is mandatory.
--
-- EXECUTION: NOT AUTHORIZED.
