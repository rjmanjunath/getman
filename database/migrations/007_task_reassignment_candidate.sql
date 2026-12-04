-- GETMAN V1
-- Migration 007: Driver cancellation and reassignment authorization
-- MySQL 8.0.16+ / InnoDB
--
-- DRAFT ONLY - DO NOT EXECUTE
-- DATABASE ACCESS: NOT AUTHORIZED
-- PRODUCTION DEPLOYMENT: HOLD
--
-- Requires reviewed migrations 001 through 006.
-- Migration 008 must reconcile offer generation before integration.
-- No automatic or forced driver reassignment.
-- Preserve original task identity and cancellation history.

ALTER TABLE tasks
    ADD UNIQUE KEY uq_task_vendor_identity (
        id,
        vendor_id
    );

ALTER TABLE task_assignments
    ADD UNIQUE KEY uq_assignment_task_worker_identity (
        id,
        task_id,
        worker_id
    );

ALTER TABLE task_events
    ADD UNIQUE KEY uq_task_event_identity (
        id,
        task_id
    );

CREATE TABLE task_driver_cancellations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_id BIGINT UNSIGNED NOT NULL,

    vendor_id BIGINT UNSIGNED NOT NULL,

    driver_worker_id BIGINT UNSIGNED NOT NULL,

    assignment_id BIGINT UNSIGNED NOT NULL,

    cancellation_event_id BIGINT UNSIGNED NOT NULL,

    cancelled_by_user_id BIGINT UNSIGNED NOT NULL,

    reason VARCHAR(1000) NOT NULL,

    cancelled_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_driver_cancel_assignment (
        assignment_id
    ),

    UNIQUE KEY uq_driver_cancel_event (
        cancellation_event_id
    ),

    UNIQUE KEY uq_driver_cancel_identity (
        id,
        task_id,
        vendor_id,
        driver_worker_id
    ),

    KEY idx_driver_cancel_history (
        task_id,
        driver_worker_id,
        cancelled_at,
        id
    ),

    CONSTRAINT fk_driver_cancel_task_vendor
        FOREIGN KEY (task_id, vendor_id)
        REFERENCES tasks(id, vendor_id),

    CONSTRAINT fk_driver_cancel_assignment
        FOREIGN KEY (
            assignment_id,
            task_id,
            driver_worker_id
        )
        REFERENCES task_assignments (
            id,
            task_id,
            worker_id
        ),

    CONSTRAINT fk_driver_cancel_event
        FOREIGN KEY (
            cancellation_event_id,
            task_id
        )
        REFERENCES task_events(id, task_id),

    CONSTRAINT fk_driver_cancel_actor
        FOREIGN KEY (cancelled_by_user_id)
        REFERENCES users(id),

    CONSTRAINT chk_driver_cancel_reason
        CHECK (CHAR_LENGTH(TRIM(reason)) > 0)

) ENGINE=InnoDB;

CREATE TABLE task_reassignment_authorizations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_id BIGINT UNSIGNED NOT NULL,

    vendor_id BIGINT UNSIGNED NOT NULL,

    driver_worker_id BIGINT UNSIGNED NOT NULL,

    cancellation_id BIGINT UNSIGNED NOT NULL,

    authorized_by_user_id BIGINT UNSIGNED NOT NULL,

    authorized_by_role ENUM(
        'ADMIN',
        'VENDOR'
    ) NOT NULL,

    offer_generation BIGINT UNSIGNED NOT NULL,

    request_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    request_fingerprint CHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    reason VARCHAR(1000) NOT NULL,

    status ENUM(
        'ACTIVE',
        'CONSUMED',
        'REVOKED',
        'SUPERSEDED',
        'EXPIRED'
    ) NOT NULL DEFAULT 'ACTIVE',

    authorized_at DATETIME(6) NOT NULL,

    expires_at DATETIME(6) NOT NULL,

    closed_at DATETIME(6) NULL,

    consumed_assignment_id BIGINT UNSIGNED NULL,

    active_task_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN status = 'ACTIVE' THEN task_id
                ELSE NULL
            END
        ) STORED,

    UNIQUE KEY uq_reassignment_active_task (
        active_task_id
    ),

    UNIQUE KEY uq_reassignment_task_generation (
        task_id,
        offer_generation
    ),

    UNIQUE KEY uq_reassignment_actor_request (
        authorized_by_user_id,
        request_id
    ),

    UNIQUE KEY uq_reassignment_consumed_assignment (
        consumed_assignment_id
    ),

    KEY idx_reassignment_history (
        task_id,
        driver_worker_id,
        authorized_at
    ),

    CONSTRAINT fk_reassignment_cancellation
        FOREIGN KEY (
            cancellation_id,
            task_id,
            vendor_id,
            driver_worker_id
        )
        REFERENCES task_driver_cancellations (
            id,
            task_id,
            vendor_id,
            driver_worker_id
        ),

    CONSTRAINT fk_reassignment_actor
        FOREIGN KEY (authorized_by_user_id)
        REFERENCES users(id),

    CONSTRAINT fk_reassignment_consumed_assignment
        FOREIGN KEY (
            consumed_assignment_id,
            task_id,
            driver_worker_id
        )
        REFERENCES task_assignments (
            id,
            task_id,
            worker_id
        ),

    CONSTRAINT chk_reassignment_role
        CHECK (
            authorized_by_role IN ('ADMIN', 'VENDOR')
        ),

    CONSTRAINT chk_reassignment_generation
        CHECK (offer_generation > 0),

    CONSTRAINT chk_reassignment_reason
        CHECK (CHAR_LENGTH(TRIM(reason)) > 0),

    CONSTRAINT chk_reassignment_request
        CHECK (CHAR_LENGTH(TRIM(request_id)) > 0),

    CONSTRAINT chk_reassignment_expiry
        CHECK (expires_at > authorized_at),

    CONSTRAINT chk_reassignment_status
        CHECK (
            status IN (
                'ACTIVE',
                'CONSUMED',
                'REVOKED',
                'SUPERSEDED',
                'EXPIRED'
            )
        ),

    CONSTRAINT chk_reassignment_closed
        CHECK (
            (
                status = 'ACTIVE'
                AND closed_at IS NULL
            )
            OR
            (
                status <> 'ACTIVE'
                AND closed_at IS NOT NULL
                AND closed_at >= authorized_at
            )
        ),

    CONSTRAINT chk_reassignment_consumption
        CHECK (
            (
                status = 'CONSUMED'
                AND consumed_assignment_id IS NOT NULL
                AND closed_at IS NOT NULL
                AND closed_at < expires_at
            )
            OR
            (
                status <> 'CONSUMED'
                AND consumed_assignment_id IS NULL
            )
        ),

    CONSTRAINT chk_reassignment_expired
        CHECK (
            status <> 'EXPIRED'
            OR (
                closed_at IS NOT NULL
                AND closed_at >= expires_at
            )
        )

) ENGINE=InnoDB;

-- TRANSACTIONAL SERVICE CONTRACT
--
-- Cancellation:
-- Verify trusted driver identity and account eligibility.
-- Verify GAS_FILLING task and active driver assignment.
-- Verify assignment method and cancellation eligibility.
-- Revoke assignment and preserve assignment history.
-- Record task event and structured cancellation record.
-- Return task to AWAITING_ASSIGNMENT.
-- Retain original device task slot.
-- Invalidate previous offers and authorizations.
-- Do not generate fresh offers immediately.
--
-- Authorization:
-- ADMIN or verified winning vendor only.
-- SUBADMIN and unrelated vendors are prohibited.
-- Revalidate account, session and authorization revision.
-- Verify current approved award and winning vendor.
-- Verify latest applicable cancellation history.
-- Verify task remains unresolved and unassigned.
-- Verify driver approval and vendor membership.
-- Reject unverified or ambiguous cancellation history.
-- Reject changed payload for an existing request ID.
-- Identical request replay must not create a new generation.
-- Supersede previous ACTIVE authorization atomically.
-- Allocate a fresh offer generation.
-- Preserve all historical authorization records.
-- Invalidate stale offers.
-- Notify eligible winning-vendor drivers.
-- Authorization does not assign the task.
--
-- Voluntary claim:
-- Verify authenticated driver and current offer generation.
-- Verify authorization is ACTIVE and unexpired.
-- Verify cancellation identity remains applicable.
-- Verify worker is approved, available and eligible.
-- Verify original device slot remains reserved.
-- Reject stale or superseded authorizations.
-- Consume authorization only with successful assignment.
-- If another eligible driver wins, supersede unused grant.
-- Preserve original task ID and public tracking ID.
--
-- Lifecycle:
-- Historical cancellation records must not be overwritten.
-- Closed authorizations must not return to ACTIVE.
-- Expired ACTIVE grants must be closed before renewal.
-- A new cancellation invalidates earlier grants.
-- All changes require one atomic transaction.
-- Audit and notification records require atomic persistence.
-- Use UTC for persisted timestamps.
--
-- LIMITATIONS
--
-- Role ENUM does not establish actual actor authority.
-- Foreign keys do not verify cancellation event semantics.
-- Foreign keys do not establish latest cancellation history.
-- Expiry must be checked using trusted transaction time.
-- Fingerprint generation and validation are service duties.
-- Generation relationship to offers is pending Migration 008.
-- Permanent history protection requires service/access controls.
-- No backfill or provisioning DML is included.
-- MySQL DDL recovery and compatibility remain unverified.
--
-- EXECUTION: NOT AUTHORIZED.
