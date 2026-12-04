-- GETMAN V1 / MySQL 8.0.16+ / InnoDB
-- DRAFT ONLY - DO NOT EXECUTE
-- DATABASE ACCESS: NOT AUTHORIZED
-- PRODUCTION DEPLOYMENT: HOLD
-- Requires reviewed migrations 001 through 010.

ALTER TABLE task_offers
    ADD UNIQUE KEY uq_offer_notification_identity (
        id,task_id,offer_generation,driver_worker_id
    );

ALTER TABLE workers
    ADD UNIQUE KEY uq_worker_notification_identity (
        id,user_id
    );

CREATE TABLE task_notification_outbox (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_id BIGINT UNSIGNED NOT NULL,
    offer_generation BIGINT UNSIGNED NOT NULL,
    offer_id BIGINT UNSIGNED NOT NULL,
    driver_worker_id BIGINT UNSIGNED NOT NULL,
    recipient_user_id BIGINT UNSIGNED NOT NULL,

    event_type ENUM(
        'DRIVER_REASSIGNMENT_OFFER'
    ) NOT NULL,

    recipient_was_offline TINYINT UNSIGNED NOT NULL,

    status ENUM(
        'PENDING',
        'PROCESSING',
        'DELIVERED',
        'SUPPRESSED',
        'DEAD_LETTER'
    ) NOT NULL DEFAULT 'PENDING',

    attempt_count INT UNSIGNED NOT NULL DEFAULT 0,

    created_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NOT NULL,
    next_attempt_at DATETIME(6) NULL,

    lease_token VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    lease_expires_at DATETIME(6) NULL,
    delivered_at DATETIME(6) NULL,
    closed_at DATETIME(6) NULL,

    last_error_code VARCHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    UNIQUE KEY uq_notification_offer_event (
        offer_id,event_type
    ),

    KEY idx_notification_dispatch (
        status,next_attempt_at,id
    ),

    KEY idx_notification_lease (
        status,lease_expires_at,id
    ),

    KEY idx_notification_recipient (
        recipient_user_id,status,id
    ),

    KEY idx_notification_task_generation (
        task_id,offer_generation,id
    ),

    CONSTRAINT fk_notification_offer
        FOREIGN KEY (
            offer_id,task_id,offer_generation,driver_worker_id
        )
        REFERENCES task_offers (
            id,task_id,offer_generation,driver_worker_id
        )
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT fk_notification_worker
        FOREIGN KEY (
            driver_worker_id,recipient_user_id
        )
        REFERENCES workers (
            id,user_id
        )
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT chk_notification_generation
        CHECK (offer_generation > 0),

    CONSTRAINT chk_notification_offline
        CHECK (recipient_was_offline IN (0,1)),

    CONSTRAINT chk_notification_expiry
        CHECK (
            expires_at = DATE_ADD(
                created_at, INTERVAL 30 MINUTE
            )
        ),

    CONSTRAINT chk_notification_schedule
        CHECK (
            (
                status = 'PENDING'
                AND next_attempt_at IS NOT NULL
                AND next_attempt_at >= created_at
                AND next_attempt_at < expires_at
            )
            OR (
                status <> 'PENDING'
                AND next_attempt_at IS NULL
            )
        ),

    CONSTRAINT chk_notification_lease
        CHECK (
            (
                status = 'PROCESSING'
                AND lease_token IS NOT NULL
                AND CHAR_LENGTH(lease_token) > 0
                AND lease_expires_at IS NOT NULL
                AND lease_expires_at > created_at
                AND lease_expires_at <= expires_at
                AND attempt_count > 0
            )
            OR (
                status <> 'PROCESSING'
                AND lease_token IS NULL
                AND lease_expires_at IS NULL
            )
        ),

    CONSTRAINT chk_notification_delivered
        CHECK (
            (
                status = 'DELIVERED'
                AND delivered_at IS NOT NULL
                AND closed_at IS NOT NULL
                AND delivered_at = closed_at
                AND delivered_at >= created_at
                AND attempt_count > 0
            )
            OR (
                status <> 'DELIVERED'
                AND delivered_at IS NULL
            )
        ),

    CONSTRAINT chk_notification_closed
        CHECK (
            (
                status IN (
                    'DELIVERED','SUPPRESSED','DEAD_LETTER'
                )
                AND closed_at IS NOT NULL
                AND closed_at >= created_at
            )
            OR (
                status IN ('PENDING','PROCESSING')
                AND closed_at IS NULL
            )
        )

) ENGINE=InnoDB;

-- SERVICE CONTRACT
-- Insert outbox records in the same renewal transaction.
-- Persist one notification per eligible offer.
-- Never send notifications before successful commit.
-- OFFLINE recipients remain eligible for deferred delivery.
-- BUSY drivers receive no fresh offer or notification.
-- No additional offers within the same generation.
-- Initial status PENDING; attempt_count zero.
-- Initial next_attempt_at equals created_at.
-- Revalidate offer, generation and recipient before dispatch.
-- Suppress expired, revoked or superseded offers.
-- Expired personal authorization blocks the affected driver only.
-- Never automatically assign a driver.
-- Use bounded retry and lease ownership verification.
-- Recover abandoned leases without duplicating business offers.
-- Use a stable notification ID for downstream deduplication.
-- Delivery is at-least-once, not guaranteed exactly-once.
-- Retain terminal notification history.
-- No credentials, tokens for authentication, or device secrets.
-- No historical backfill or provisioning DML.
-- Dispatcher lock order and retry policy require separate review.
-- External delivery and database commit are not atomic.
-- MySQL compatibility and DDL recovery remain unverified.
-- EXECUTION: NOT AUTHORIZED.
