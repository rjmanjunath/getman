-- GETMAN V1
-- Migration 003: Tasks, driver offers and technician assignments
-- MySQL 8.0 / InnoDB
-- DRAFT ONLY - DO NOT EXECUTE
-- Requires migrations 001, 001a and 002.
--
-- Authorization, eligibility, atomic claims and notifications
-- must be implemented in transactional backend services.

CREATE TABLE tasks (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    auction_id BIGINT UNSIGNED NOT NULL,
    award_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,

    task_type ENUM('GAS_FILLING','SERVICE') NOT NULL,

    status ENUM(
        'AWAITING_ASSIGNMENT',
        'OFFERED',
        'ASSIGNED',
        'EN_ROUTE',
        'ON_SITE',
        'IN_PROGRESS',
        'AWAITING_VENDOR_APPROVAL',
        'AWAITING_FINAL_APPROVAL',
        'COMPLETED',
        'REJECTED',
        'CANCELLED'
    ) NOT NULL DEFAULT 'AWAITING_ASSIGNMENT',

    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    UNIQUE KEY uq_task_auction (auction_id),

    FOREIGN KEY (auction_id) REFERENCES auctions(id),
    FOREIGN KEY (award_id) REFERENCES auction_awards(id),
    FOREIGN KEY (vendor_id) REFERENCES vendors(id),

    INDEX idx_task_vendor_status (vendor_id, status),
    INDEX idx_task_type_status (task_type, status)
) ENGINE=InnoDB;

CREATE TABLE task_offers (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    task_id BIGINT UNSIGNED NOT NULL,
    driver_worker_id BIGINT UNSIGNED NOT NULL,

    status ENUM(
        'PENDING',
        'ACCEPTED',
        'EXPIRED',
        'REVOKED'
    ) NOT NULL DEFAULT 'PENDING',

    offered_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    accepted_at DATETIME(6),
    expires_at DATETIME(6),

    UNIQUE KEY uq_task_driver_offer
        (task_id, driver_worker_id),

    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (driver_worker_id) REFERENCES workers(id),

    INDEX idx_driver_pending_offers
        (driver_worker_id, status),
    INDEX idx_task_offer_status
        (task_id, status)
) ENGINE=InnoDB;

CREATE TABLE task_assignments (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    task_id BIGINT UNSIGNED NOT NULL,
    worker_id BIGINT UNSIGNED NOT NULL,

    assignment_method ENUM(
        'DRIVER_ACCEPTANCE',
        'VENDOR_TECHNICIAN_ASSIGNMENT'
    ) NOT NULL,

    status ENUM(
        'ACTIVE',
        'REVOKED',
        'COMPLETED'
    ) NOT NULL DEFAULT 'ACTIVE',

    assigned_by_user_id BIGINT UNSIGNED,
    assigned_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    ended_at DATETIME(6),
    end_reason TEXT,

    active_task_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN status = 'ACTIVE' THEN task_id
                ELSE NULL
            END
        ) STORED,

    UNIQUE KEY uq_active_task_assignment (active_task_id),

    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (worker_id) REFERENCES workers(id),
    FOREIGN KEY (assigned_by_user_id) REFERENCES users(id),

    INDEX idx_worker_active_assignment (worker_id, status),
    INDEX idx_task_assignment_history (task_id, assigned_at)
) ENGINE=InnoDB;

CREATE TABLE task_events (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    task_id BIGINT UNSIGNED NOT NULL,
    actor_user_id BIGINT UNSIGNED,

    event_type VARCHAR(100) NOT NULL,
    previous_status VARCHAR(50),
    new_status VARCHAR(50),
    event_details JSON,

    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (actor_user_id) REFERENCES users(id),

    INDEX idx_task_events (task_id, created_at)
) ENGINE=InnoDB;
