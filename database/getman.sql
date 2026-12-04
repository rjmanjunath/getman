-- GETMAN MASTER V2.1 | Permanent fresh-install schema
-- MySQL 8.0; 75 tables; fresh installation only, not an upgrade script.
-- V2.1 requires clean-install and security regression validation before use.
-- Run through a privileged maintenance installer; never through getman_app.
-- Prerequisite: provision locked getman_schema_owner@localhost with only
-- required GETMAN privileges. Installer must be authorized to set DEFINER
-- and create triggers with binary logging enabled (Error 1419).
-- Do not change global binary logging settings to bypass this requirement.
-- DATA_LOGGER and getman_auth_private are not modified by this file.
-- External DATA_LOGGER ID 1 maps to internal SUPER_ADMIN; local ID is dynamic.
-- External role remains ADMIN; independent GETMAN credentials are required.
-- No default credentials or external identity records are seeded.
-- Onboarding and Subadmin source policy remain subject to authorization.
-- Trusted backend must verify actor sessions and restrict privileged writes.

CREATE DATABASE getman
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;

USE getman;

-- GETMAN MASTER DATABASE SCHEMA
-- Expected tables: 75
-- Status: V2.1 validation pending
-- Fresh installation only
-- DATA_LOGGER remains separate


-- SOURCE: 00-base.sql
-- TABLE: users
-- Purpose: Local user accounts and authentication status.
CREATE TABLE users (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(200) NOT NULL,
    phone VARCHAR(30),
    status ENUM('PENDING','ACTIVE','SUSPENDED','DISABLED')
        NOT NULL DEFAULT 'PENDING',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB;

-- TABLE: roles
-- Purpose: Application role definitions.
CREATE TABLE roles (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(50) NOT NULL UNIQUE,
    description VARCHAR(255)
) ENGINE=InnoDB;

-- TABLE: user_roles
-- Purpose: User-to-role membership relationships.
CREATE TABLE user_roles (
    user_id BIGINT UNSIGNED NOT NULL,
    role_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (user_id, role_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (role_id) REFERENCES roles(id)
) ENGINE=InnoDB;

-- TABLE: permissions
-- Purpose: Application permission definitions.
CREATE TABLE permissions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(255)
) ENGINE=InnoDB;

-- TABLE: subadmin_permissions
-- Purpose: Subadmin permissions records and associated relationships.
CREATE TABLE subadmin_permissions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    subadmin_user_id BIGINT UNSIGNED NOT NULL,
    permission_id BIGINT UNSIGNED NOT NULL,
    granted_by_admin_id BIGINT UNSIGNED NOT NULL,
    granted_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    revoked_at DATETIME(6),
    revoked_by_admin_id BIGINT UNSIGNED,
    FOREIGN KEY (subadmin_user_id) REFERENCES users(id),
    FOREIGN KEY (permission_id) REFERENCES permissions(id),
    FOREIGN KEY (granted_by_admin_id) REFERENCES users(id),
    FOREIGN KEY (revoked_by_admin_id) REFERENCES users(id),
    INDEX idx_subadmin_permission_active
        (subadmin_user_id, permission_id, revoked_at)
) ENGINE=InnoDB;

-- TABLE: vendors
-- Purpose: Vendors records and associated relationships.
CREATE TABLE vendors (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    owner_user_id BIGINT UNSIGNED NOT NULL,
    business_name VARCHAR(255) NOT NULL,
    registration_number VARCHAR(100),
    status ENUM(
        'PENDING','APPROVED','REJECTED',
        'SUSPENDED','BLACKLISTED'
    ) NOT NULL DEFAULT 'PENDING',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
    FOREIGN KEY (owner_user_id) REFERENCES users(id),
    INDEX idx_vendor_status (status)
) ENGINE=InnoDB;

-- TABLE: workers
-- Purpose: Workers records and associated relationships.
CREATE TABLE workers (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL UNIQUE,
    worker_type ENUM('DRIVER','TECHNICIAN') NOT NULL,
    approval_status ENUM(
        'PENDING','APPROVED','REJECTED','SUSPENDED'
    ) NOT NULL DEFAULT 'PENDING',
    availability_status ENUM(
        'OFFLINE','AVAILABLE','BUSY'
    ) NOT NULL DEFAULT 'OFFLINE',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    FOREIGN KEY (user_id) REFERENCES users(id),
    INDEX idx_worker_eligibility
        (worker_type, approval_status, availability_status)
) ENGINE=InnoDB;

-- TABLE: vendor_workers
-- Purpose: Vendor workers records and associated relationships.
CREATE TABLE vendor_workers (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    vendor_id BIGINT UNSIGNED NOT NULL,
    worker_id BIGINT UNSIGNED NOT NULL,
    membership_status ENUM(
        'PENDING','ACTIVE','INACTIVE','REMOVED'
    ) NOT NULL DEFAULT 'PENDING',
    joined_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    ended_at DATETIME(6),
    FOREIGN KEY (vendor_id) REFERENCES vendors(id),
    FOREIGN KEY (worker_id) REFERENCES workers(id),
    INDEX idx_vendor_worker (vendor_id, membership_status),
    INDEX idx_worker_membership (worker_id, membership_status)
) ENGINE=InnoDB;

-- TABLE: audit_events
-- Purpose: Audit events records and associated relationships.
CREATE TABLE audit_events (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    actor_user_id BIGINT UNSIGNED,
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(100) NOT NULL,
    entity_id BIGINT UNSIGNED,
    event_details JSON,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    FOREIGN KEY (actor_user_id) REFERENCES users(id),
    INDEX idx_audit_entity (entity_type, entity_id),
    INDEX idx_audit_created (created_at)
) ENGINE=InnoDB;

ALTER TABLE subadmin_permissions
    ADD COLUMN active_permission_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN revoked_at IS NULL THEN permission_id
                ELSE NULL
            END
        ) STORED,
    ADD UNIQUE KEY uq_active_subadmin_permission
        (subadmin_user_id, active_permission_id);

ALTER TABLE vendor_workers
    ADD COLUMN active_worker_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN membership_status = 'ACTIVE' THEN worker_id
                ELSE NULL
            END
        ) STORED,
    ADD UNIQUE KEY uq_active_worker_membership
        (active_worker_id);

-- TABLE: vendor_status_history
-- Purpose: Vendor status history records and associated relationships.
CREATE TABLE vendor_status_history (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    vendor_id BIGINT UNSIGNED NOT NULL,
    previous_status VARCHAR(30),
    new_status VARCHAR(30) NOT NULL,
    reason TEXT NOT NULL,
    actor_user_id BIGINT UNSIGNED NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    FOREIGN KEY (vendor_id) REFERENCES vendors(id),
    FOREIGN KEY (actor_user_id) REFERENCES users(id),

    INDEX idx_vendor_status_history
        (vendor_id, created_at)
) ENGINE=InnoDB;

-- TABLE: worker_approval_history
-- Purpose: Worker approval history records and associated relationships.
CREATE TABLE worker_approval_history (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    worker_id BIGINT UNSIGNED NOT NULL,
    previous_status VARCHAR(30),
    new_status VARCHAR(30) NOT NULL,
    reason TEXT,
    actor_user_id BIGINT UNSIGNED NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    FOREIGN KEY (worker_id) REFERENCES workers(id),
    FOREIGN KEY (actor_user_id) REFERENCES users(id),

    INDEX idx_worker_approval_history
        (worker_id, created_at)
) ENGINE=InnoDB;

-- TABLE: permission_audit
-- Purpose: Permission audit records and associated relationships.
CREATE TABLE permission_audit (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    subadmin_user_id BIGINT UNSIGNED NOT NULL,
    permission_id BIGINT UNSIGNED NOT NULL,
    action ENUM('GRANTED','REVOKED') NOT NULL,
    actor_admin_id BIGINT UNSIGNED NOT NULL,
    reason TEXT,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    FOREIGN KEY (subadmin_user_id) REFERENCES users(id),
    FOREIGN KEY (permission_id) REFERENCES permissions(id),
    FOREIGN KEY (actor_admin_id) REFERENCES users(id),

    INDEX idx_permission_audit
        (subadmin_user_id, created_at)
) ENGINE=InnoDB;

-- TABLE: device_references
-- Purpose: Device references records and associated relationships.
CREATE TABLE device_references (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    external_device_id VARCHAR(150) NOT NULL UNIQUE,
    external_customer_id VARCHAR(150),
    device_name VARCHAR(200),
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB;

-- TABLE: auctions
-- Purpose: Auctions records and associated relationships.
CREATE TABLE auctions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    device_reference_id BIGINT UNSIGNED NOT NULL,
    auction_type ENUM('GAS_FILLING','SERVICE') NOT NULL,
    status ENUM(
        'DRAFT','OPEN','BIDDING_CLOSED',
        'AWARD_PENDING','AWARDED','CANCELLED'
    ) NOT NULL DEFAULT 'DRAFT',

    auction_gas_percentage DECIMAL(5,2),
    estimated_gas_quantity DECIMAL(12,3),

    description TEXT,
    opened_at DATETIME(6),
    bidding_closes_at DATETIME(6),
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    FOREIGN KEY (device_reference_id)
        REFERENCES device_references(id),

    CONSTRAINT chk_auction_gas_percentage
        CHECK (
            auction_gas_percentage IS NULL OR
            auction_gas_percentage BETWEEN 0 AND 100
        ),

    CONSTRAINT chk_auction_estimated_quantity
        CHECK (
            estimated_gas_quantity IS NULL OR
            estimated_gas_quantity >= 0
        ),

    INDEX idx_auction_status (auction_type, status),
    INDEX idx_auction_device (device_reference_id)
) ENGINE=InnoDB;

-- TABLE: auction_bids
-- Purpose: Auction bids records and associated relationships.
CREATE TABLE auction_bids (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    auction_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,

    bid_amount DECIMAL(14,2) NOT NULL,
    currency_code CHAR(3) NOT NULL DEFAULT 'INR',
    pricing_details JSON,

    status ENUM(
        'SUBMITTED','WITHDRAWN','REJECTED','SELECTED'
    ) NOT NULL DEFAULT 'SUBMITTED',

    submitted_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    FOREIGN KEY (auction_id) REFERENCES auctions(id),
    FOREIGN KEY (vendor_id) REFERENCES vendors(id),

    CONSTRAINT chk_bid_amount CHECK (bid_amount >= 0),

    INDEX idx_bid_auction (auction_id, status),
    INDEX idx_bid_vendor (vendor_id)
) ENGINE=InnoDB;

-- TABLE: auction_awards
-- Purpose: Auction awards records and associated relationships.
CREATE TABLE auction_awards (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    auction_id BIGINT UNSIGNED NOT NULL,
    winning_bid_id BIGINT UNSIGNED NOT NULL,
    winning_vendor_id BIGINT UNSIGNED NOT NULL,

    status ENUM(
        'PENDING_APPROVAL','APPROVED','REJECTED','REVOKED'
    ) NOT NULL DEFAULT 'PENDING_APPROVAL',

    proposed_by_user_id BIGINT UNSIGNED NOT NULL,
    approved_by_user_id BIGINT UNSIGNED,
    approval_reason TEXT,

    proposed_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    decided_at DATETIME(6),

    FOREIGN KEY (auction_id) REFERENCES auctions(id),
    FOREIGN KEY (winning_bid_id) REFERENCES auction_bids(id),
    FOREIGN KEY (winning_vendor_id) REFERENCES vendors(id),
    FOREIGN KEY (proposed_by_user_id) REFERENCES users(id),
    FOREIGN KEY (approved_by_user_id) REFERENCES users(id),

    INDEX idx_award_auction (auction_id, status)
) ENGINE=InnoDB;

-- TABLE: auction_events
-- Purpose: Auction events records and associated relationships.
CREATE TABLE auction_events (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    auction_id BIGINT UNSIGNED NOT NULL,
    actor_user_id BIGINT UNSIGNED,
    event_type VARCHAR(100) NOT NULL,
    event_details JSON,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    FOREIGN KEY (auction_id) REFERENCES auctions(id),
    FOREIGN KEY (actor_user_id) REFERENCES users(id),

    INDEX idx_auction_events (auction_id, created_at)
) ENGINE=InnoDB;

ALTER TABLE auction_awards
    ADD COLUMN approved_auction_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN status = 'APPROVED' THEN auction_id
                ELSE NULL
            END
        ) STORED,
    ADD UNIQUE KEY uq_approved_auction_award
        (approved_auction_id);

-- TABLE: tasks
-- Purpose: Tasks records and associated relationships.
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

-- TABLE: task_offers
-- Purpose: Task offers records and associated relationships.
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

-- TABLE: task_assignments
-- Purpose: Task assignments records and associated relationships.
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

-- TABLE: task_events
-- Purpose: Task events records and associated relationships.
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

ALTER TABLE task_assignments
    ADD CONSTRAINT chk_assignment_end_time
        CHECK (
            (status = 'ACTIVE' AND ended_at IS NULL)
            OR
            (status <> 'ACTIVE' AND ended_at IS NOT NULL)
        );

ALTER TABLE auction_bids
    ADD UNIQUE KEY uq_bid_identity_auction_vendor
        (id, auction_id, vendor_id);

ALTER TABLE auction_awards
    ADD CONSTRAINT fk_award_winning_bid_consistency
        FOREIGN KEY (
            winning_bid_id,
            auction_id,
            winning_vendor_id
        )
        REFERENCES auction_bids (
            id,
            auction_id,
            vendor_id
        );

ALTER TABLE auction_awards
    ADD UNIQUE KEY uq_award_identity_auction_vendor
        (id, auction_id, winning_vendor_id);

ALTER TABLE tasks
    ADD CONSTRAINT fk_task_award_consistency
        FOREIGN KEY (
            award_id,
            auction_id,
            vendor_id
        )
        REFERENCES auction_awards (
            id,
            auction_id,
            winning_vendor_id
        );

ALTER TABLE vendors
    ADD COLUMN public_id VARCHAR(40) NULL,
    ADD UNIQUE KEY uq_vendors_public_id (public_id);

ALTER TABLE workers
    ADD COLUMN public_id VARCHAR(40) NULL,
    ADD UNIQUE KEY uq_workers_public_id (public_id);

ALTER TABLE auctions
    ADD COLUMN public_id VARCHAR(40) NULL,
    ADD UNIQUE KEY uq_auctions_public_id (public_id);

ALTER TABLE tasks
    ADD COLUMN public_id VARCHAR(40) NULL,
    ADD UNIQUE KEY uq_tasks_public_id (public_id);

-- TABLE: auth_user_revisions
-- Purpose: Auth user revisions records and associated relationships.
CREATE TABLE auth_user_revisions (
    user_id BIGINT UNSIGNED NOT NULL PRIMARY KEY,

    authorization_revision BIGINT UNSIGNED
        NOT NULL DEFAULT 1,

    updated_at DATETIME(6)
        NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    CONSTRAINT fk_auth_revision_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT,

    CONSTRAINT chk_auth_revision_positive
        CHECK (authorization_revision >= 1)
) ENGINE=InnoDB;

-- TABLE: auth_sessions
-- Purpose: Auth sessions records and associated relationships.
CREATE TABLE auth_sessions (
    session_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,

    user_id BIGINT UNSIGNED NOT NULL,

    issued_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NOT NULL,
    last_activity_at DATETIME(6) NOT NULL,

    authorization_revision BIGINT UNSIGNED NOT NULL,

    revoked_at DATETIME(6) NULL,

    CONSTRAINT fk_auth_session_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT,

    CONSTRAINT chk_auth_session_chronology
        CHECK (
            issued_at <= last_activity_at
            AND last_activity_at < expires_at
        ),

    CONSTRAINT chk_auth_session_revocation
        CHECK (
            revoked_at IS NULL
            OR revoked_at >= issued_at
        ),

    INDEX idx_auth_sessions_user
        (user_id, revoked_at, expires_at),

    INDEX idx_auth_sessions_revision
        (user_id, authorization_revision)
) ENGINE=InnoDB;

-- TABLE: auth_refresh_tokens
-- Purpose: Auth refresh tokens records and associated relationships.
CREATE TABLE auth_refresh_tokens (
    token_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,

    session_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    token_hash CHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    issued_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NOT NULL,

    consumed_at DATETIME(6) NULL,
    revoked_at DATETIME(6) NULL,

    replaced_by_token_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    active_session_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin
        GENERATED ALWAYS AS (
            CASE
                WHEN consumed_at IS NULL
                     AND revoked_at IS NULL
                THEN session_id
                ELSE NULL
            END
        ) STORED,

    CONSTRAINT fk_refresh_session
        FOREIGN KEY (session_id)
        REFERENCES auth_sessions(session_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_refresh_replacement
        FOREIGN KEY (replaced_by_token_id)
        REFERENCES auth_refresh_tokens(token_id)
        ON DELETE RESTRICT,

    CONSTRAINT chk_refresh_expiry
        CHECK (expires_at > issued_at),

    CONSTRAINT chk_refresh_consumed
        CHECK (
            consumed_at IS NULL
            OR consumed_at >= issued_at
        ),

    CONSTRAINT chk_refresh_revoked
        CHECK (
            revoked_at IS NULL
            OR revoked_at >= issued_at
        ),

    CONSTRAINT chk_refresh_replacement
        CHECK (
            replaced_by_token_id IS NULL
            OR consumed_at IS NOT NULL
        ),

    CONSTRAINT chk_refresh_hash_length
        CHECK (CHAR_LENGTH(token_hash) = 64),

    UNIQUE KEY uq_refresh_token_hash (token_hash),

    UNIQUE KEY uq_refresh_active_session (active_session_id),

    UNIQUE KEY uq_refresh_replacement (replaced_by_token_id),

    INDEX idx_refresh_session (session_id, expires_at)
) ENGINE=InnoDB;

ALTER TABLE auctions
    ADD UNIQUE KEY uq_auction_device_type_identity (
        id,
        device_reference_id,
        auction_type
    );

ALTER TABLE tasks
    ADD UNIQUE KEY uq_task_auction_type_identity (
        id,
        auction_id,
        task_type
    );

-- TABLE: device_task_slots
-- Purpose: Device and task-type occupancy constraints.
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

-- TABLE: task_driver_cancellations
-- Purpose: Task driver cancellations records and associated relationships.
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

-- TABLE: task_reassignment_authorizations
-- Purpose: Authorization records for renewed task assignment.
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

-- TABLE: task_offer_generations
-- Purpose: Task offer generations records and associated relationships.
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

ALTER TABLE task_offers
    ADD UNIQUE KEY uq_offer_claim_receipt_identity
    (id, task_id, driver_worker_id, offer_generation);

-- TABLE: driver_claim_receipts
-- Purpose: Receipts for driver task claim requests.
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

-- TABLE: task_reassignment_authority_evidence
-- Purpose: Task reassignment authority evidence records and associated relationships.
CREATE TABLE task_reassignment_authority_evidence (
    evidence_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    authorization_id BIGINT UNSIGNED NOT NULL,
    task_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,
    driver_worker_id BIGINT UNSIGNED NOT NULL,
    cancellation_id BIGINT UNSIGNED NOT NULL,
    offer_generation BIGINT UNSIGNED NOT NULL,

    actor_user_id BIGINT UNSIGNED NOT NULL,
    actor_role ENUM('ADMIN','VENDOR') NOT NULL,

    actor_session_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    authorization_revision BIGINT UNSIGNED NOT NULL,

    operation ENUM(
        'GAS_TASK_AUTHORIZE_REASSIGNMENT'
    ) NOT NULL,

    request_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    request_fingerprint CHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    reason VARCHAR(1000) NOT NULL,

    authorized_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NOT NULL,

    account_active_at_authorization
        TINYINT UNSIGNED NOT NULL,

    session_valid_at_authorization
        TINYINT UNSIGNED NOT NULL,

    revision_current_at_authorization
        TINYINT UNSIGNED NOT NULL,

    role_verified_at_authorization
        TINYINT UNSIGNED NOT NULL,

    winning_vendor_verified_at_authorization
        TINYINT UNSIGNED NOT NULL,

    resource_verified_at_authorization
        TINYINT UNSIGNED NOT NULL,

    winning_vendor_owned_at_authorization
        TINYINT UNSIGNED NOT NULL,

    UNIQUE KEY uq_authority_evidence_grant (
        authorization_id
    ),

    KEY idx_authority_evidence_task (
        task_id, evidence_id
    ),

    CONSTRAINT fk_authority_evidence_grant
        FOREIGN KEY (authorization_id)
        REFERENCES task_reassignment_authorizations(id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_authority_evidence_actor
        FOREIGN KEY (actor_user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_authority_evidence_generation
        FOREIGN KEY (task_id, offer_generation)
        REFERENCES task_offer_generations(
            task_id, offer_generation
        )
        ON DELETE RESTRICT,

    CONSTRAINT fk_authority_evidence_cancellation
        FOREIGN KEY (
            cancellation_id,
            task_id,
            vendor_id,
            driver_worker_id
        )
        REFERENCES task_driver_cancellations(
            id,
            task_id,
            vendor_id,
            driver_worker_id
        )
        ON DELETE RESTRICT,

    CONSTRAINT chk_authority_evidence_revision
        CHECK (authorization_revision > 0),

    CONSTRAINT chk_authority_evidence_generation
        CHECK (offer_generation > 0),

    CONSTRAINT chk_authority_evidence_expiry
        CHECK (expires_at > authorized_at),

    CONSTRAINT chk_authority_evidence_reason
        CHECK (CHAR_LENGTH(TRIM(reason)) > 0),

    CONSTRAINT chk_authority_evidence_request
        CHECK (CHAR_LENGTH(TRIM(request_id)) > 0),

    CONSTRAINT chk_authority_evidence_session
        CHECK (CHAR_LENGTH(TRIM(actor_session_id)) > 0),

    CONSTRAINT chk_authority_evidence_verified
        CHECK (
            account_active_at_authorization = 1
            AND session_valid_at_authorization = 1
            AND revision_current_at_authorization = 1
            AND role_verified_at_authorization = 1
            AND winning_vendor_verified_at_authorization = 1
            AND resource_verified_at_authorization = 1
        ),

    CONSTRAINT chk_authority_evidence_vendor_owner
        CHECK (
            winning_vendor_owned_at_authorization IN (0,1)
            AND (
                actor_role = 'ADMIN'
                OR winning_vendor_owned_at_authorization = 1
            )
        )

) ENGINE=InnoDB;

ALTER TABLE task_offers
    ADD UNIQUE KEY uq_offer_notification_identity (
        id,task_id,offer_generation,driver_worker_id
    );

ALTER TABLE workers
    ADD UNIQUE KEY uq_worker_notification_identity (
        id,user_id
    );

-- TABLE: task_notification_outbox
-- Purpose: Task notification outbox records and associated relationships.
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

-- TABLE: customers
-- Purpose: Customers records and associated relationships.
CREATE TABLE customers (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    customer_type ENUM(
        'INDIVIDUAL',
        'ORGANIZATION'
    ) NOT NULL,

    display_name VARCHAR(255) NOT NULL,

    customer_status ENUM(
        'PENDING',
        'ACTIVE',
        'SUSPENDED',
        'INACTIVE'
    ) NOT NULL DEFAULT 'PENDING',

    created_by_user_id BIGINT UNSIGNED NOT NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,

    CONSTRAINT fk_customer_creator
        FOREIGN KEY (created_by_user_id)
        REFERENCES users(id),

    CONSTRAINT chk_customer_name
        CHECK (CHAR_LENGTH(TRIM(display_name)) > 0),

    CONSTRAINT chk_customer_time
        CHECK (updated_at >= created_at),

    INDEX idx_customer_status (
        customer_status, id
    )

) ENGINE=InnoDB;

-- TABLE: customer_users
-- Purpose: Customer users records and associated relationships.
CREATE TABLE customer_users (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    customer_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,

    membership_role ENUM(
        'OWNER',
        'MANAGER',
        'VIEWER'
    ) NOT NULL,

    granted_by_user_id BIGINT UNSIGNED NOT NULL,
    granted_at DATETIME(6) NOT NULL,
    revoked_at DATETIME(6) NULL,

    active_user_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN revoked_at IS NULL
                THEN user_id
                ELSE NULL
            END
        ) STORED,

    UNIQUE KEY uq_customer_active_user (
        customer_id, active_user_id
    ),

    CONSTRAINT fk_cu_customer
        FOREIGN KEY (customer_id)
        REFERENCES customers(id),

    CONSTRAINT fk_cu_user
        FOREIGN KEY (user_id)
        REFERENCES users(id),

    CONSTRAINT fk_cu_grantor
        FOREIGN KEY (granted_by_user_id)
        REFERENCES users(id),

    CONSTRAINT chk_cu_revocation
        CHECK (
            revoked_at IS NULL
            OR revoked_at >= granted_at
        ),

    INDEX idx_cu_user (
        user_id, revoked_at
    )

) ENGINE=InnoDB;

-- TABLE: device_access_grants
-- Purpose: Device access grants records and associated relationships.
CREATE TABLE device_access_grants (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    user_id BIGINT UNSIGNED NOT NULL,
    device_id BIGINT UNSIGNED NOT NULL,

    access_scope ENUM(
        'DEVICE_SUMMARY',
        'CURRENT_READING',
        'READING_HISTORY',
        'TASK_HISTORY'
    ) NOT NULL,

    granted_by_user_id BIGINT UNSIGNED NOT NULL,

    granted_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NULL,
    revoked_at DATETIME(6) NULL,

    revoked_by_user_id BIGINT UNSIGNED NULL,
    revocation_reason VARCHAR(1000) NULL,

    unrevoked_user_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN revoked_at IS NULL
                THEN user_id
                ELSE NULL
            END
        ) STORED,

    UNIQUE KEY uq_dag_unrevoked (
        unrevoked_user_id,
        device_id,
        access_scope
    ),

    CONSTRAINT fk_dag_user
        FOREIGN KEY (user_id)
        REFERENCES users(id),

    CONSTRAINT fk_dag_grantor
        FOREIGN KEY (granted_by_user_id)
        REFERENCES users(id),

    CONSTRAINT fk_dag_revoker
        FOREIGN KEY (revoked_by_user_id)
        REFERENCES users(id),

    CONSTRAINT chk_dag_expiry
        CHECK (
            expires_at IS NULL
            OR expires_at > granted_at
        ),

    CONSTRAINT chk_dag_revocation
        CHECK (
            (
                revoked_at IS NULL
                AND revoked_by_user_id IS NULL
                AND revocation_reason IS NULL
            )
            OR
            (
                revoked_at IS NOT NULL
                AND revoked_at >= granted_at
                AND revoked_by_user_id IS NOT NULL
                AND revocation_reason IS NOT NULL
                AND CHAR_LENGTH(TRIM(revocation_reason)) > 0
            )
        ),

    INDEX idx_dag_device (
        device_id, revoked_at
    ),

    INDEX idx_dag_expiry (
        expires_at
    )

) ENGINE=InnoDB;

-- TABLE: gas_filling_contracts
-- Purpose: Gas filling contracts records and associated relationships.
CREATE TABLE gas_filling_contracts (
    task_id BIGINT UNSIGNED PRIMARY KEY,
    vendor_id BIGINT UNSIGNED NOT NULL,

    completion_basis ENUM(
        'TARGET_PERCENTAGE',
        'CONTRACTED_QUANTITY'
    ) NOT NULL,

    target_percentage DECIMAL(7,4) NULL,
    contracted_quantity_kg DECIMAL(18,6) NULL,

    contract_status ENUM(
        'OPEN',
        'FULFILMENT_REVIEW',
        'FULFILLED',
        'CANCELLED'
    ) NOT NULL DEFAULT 'OPEN',

    created_at DATETIME(6) NOT NULL,
    created_by_user_id BIGINT UNSIGNED NOT NULL,
    closed_at DATETIME(6) NULL,

    CONSTRAINT fk_gfc_task_vendor
        FOREIGN KEY (task_id, vendor_id)
        REFERENCES tasks(id, vendor_id),

    CONSTRAINT fk_gfc_creator
        FOREIGN KEY (created_by_user_id)
        REFERENCES users(id),

    CONSTRAINT chk_gfc_completion_basis
        CHECK (
            (
                completion_basis = 'TARGET_PERCENTAGE'
                AND target_percentage IS NOT NULL
                AND target_percentage > 0
                AND target_percentage <= 100
                AND contracted_quantity_kg IS NULL
            )
            OR
            (
                completion_basis = 'CONTRACTED_QUANTITY'
                AND contracted_quantity_kg IS NOT NULL
                AND contracted_quantity_kg > 0
                AND target_percentage IS NULL
            )
        ),

    CONSTRAINT chk_gfc_closed_time
        CHECK (
            (
                contract_status IN (
                    'OPEN', 'FULFILMENT_REVIEW'
                )
                AND closed_at IS NULL
            )
            OR
            (
                contract_status IN (
                    'FULFILLED', 'CANCELLED'
                )
                AND closed_at IS NOT NULL
                AND closed_at >= created_at
            )
        ),

    INDEX idx_gfc_vendor_status (
        vendor_id, contract_status
    )

) ENGINE=InnoDB;

-- TABLE: gas_filling_sessions
-- Purpose: Gas filling sessions records and associated relationships.
CREATE TABLE gas_filling_sessions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_id BIGINT UNSIGNED NOT NULL,
    assignment_id BIGINT UNSIGNED NOT NULL,
    driver_worker_id BIGINT UNSIGNED NOT NULL,

    session_number BIGINT UNSIGNED NOT NULL,

    session_status ENUM(
        'ASSIGNED',
        'ON_SITE',
        'BEFORE_PROOF_SUBMITTED',
        'FILLING',
        'AFTER_PROOF_PENDING',
        'PROOF_SUBMITTED',
        'CANCELLED'
    ) NOT NULL DEFAULT 'ASSIGNED',

    created_at DATETIME(6) NOT NULL,
    arrived_at DATETIME(6) NULL,
    filling_started_at DATETIME(6) NULL,
    filling_ended_at DATETIME(6) NULL,
    ended_at DATETIME(6) NULL,

    active_task_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN session_status NOT IN (
                    'PROOF_SUBMITTED',
                    'CANCELLED'
                )
                THEN task_id
                ELSE NULL
            END
        ) STORED,

    UNIQUE KEY uq_gfs_active_task (
        active_task_id
    ),

    UNIQUE KEY uq_gfs_session_number (
        task_id, session_number
    ),

    UNIQUE KEY uq_gfs_assignment (
        assignment_id
    ),

    UNIQUE KEY uq_gfs_identity (
        id, task_id, driver_worker_id
    ),

    CONSTRAINT fk_gfs_contract
        FOREIGN KEY (task_id)
        REFERENCES gas_filling_contracts(task_id),

    CONSTRAINT fk_gfs_assignment_identity
        FOREIGN KEY (
            assignment_id,
            task_id,
            driver_worker_id
        )
        REFERENCES task_assignments (
            id, task_id, worker_id
        ),

    CONSTRAINT chk_gfs_session_number
        CHECK (session_number > 0),

    CONSTRAINT chk_gfs_arrival
        CHECK (
            arrived_at IS NULL
            OR arrived_at >= created_at
        ),

    CONSTRAINT chk_gfs_start
        CHECK (
            filling_started_at IS NULL
            OR (
                arrived_at IS NOT NULL
                AND filling_started_at >= arrived_at
            )
        ),

    CONSTRAINT chk_gfs_filling_end
        CHECK (
            filling_ended_at IS NULL
            OR (
                filling_started_at IS NOT NULL
                AND filling_ended_at >= filling_started_at
            )
        ),

    CONSTRAINT chk_gfs_terminal_time
        CHECK (
            (
                session_status IN (
                    'PROOF_SUBMITTED',
                    'CANCELLED'
                )
                AND ended_at IS NOT NULL
                AND ended_at >= created_at
                AND (
                    arrived_at IS NULL
                    OR ended_at >= arrived_at
                )
                AND (
                    filling_started_at IS NULL
                    OR ended_at >= filling_started_at
                )
                AND (
                    filling_ended_at IS NULL
                    OR ended_at >= filling_ended_at
                )
            )
            OR
            (
                session_status NOT IN (
                    'PROOF_SUBMITTED',
                    'CANCELLED'
                )
                AND ended_at IS NULL
            )
        ),

    CONSTRAINT chk_gfs_proof_submission
        CHECK (
            session_status <> 'PROOF_SUBMITTED'
            OR filling_ended_at IS NOT NULL
        ),

    INDEX idx_gfs_driver_history (
        driver_worker_id, created_at
    ),

    INDEX idx_gfs_task_status (
        task_id, session_status
    )

) ENGINE=InnoDB;

ALTER TABLE gas_filling_sessions
    ADD UNIQUE KEY uq_gfs_session_task (
        id, task_id
    );

ALTER TABLE task_offer_generations

    ADD COLUMN generation_type ENUM(
        'INITIAL',
        'CONTINUATION',
        'REASSIGNMENT'
    ) NULL,

    ADD COLUMN preceding_session_id
        BIGINT UNSIGNED NULL,

    ADD CONSTRAINT fk_generation_preceding_session
        FOREIGN KEY (
            preceding_session_id,
            task_id
        )
        REFERENCES gas_filling_sessions (
            id, task_id
        ),

    ADD CONSTRAINT chk_generation_purpose
        CHECK (
            (
                generation_type IS NULL
                AND preceding_session_id IS NULL
            )
            OR
            (
                generation_type IS NOT NULL
                AND (
                    (
                        generation_type = 'INITIAL'
                        AND offer_generation = 0
                        AND preceding_session_id IS NULL
                    )
                    OR
                    (
                        generation_type = 'CONTINUATION'
                        AND offer_generation > 0
                        AND preceding_session_id IS NOT NULL
                    )
                    OR
                    (
                        generation_type = 'REASSIGNMENT'
                        AND offer_generation > 0
                        AND preceding_session_id IS NULL
                    )
                )
            )
        );

-- TABLE: gas_filling_proofs
-- Purpose: Gas filling evidence and proof records.
CREATE TABLE gas_filling_proofs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    session_id BIGINT UNSIGNED NOT NULL,
    task_id BIGINT UNSIGNED NOT NULL,
    driver_worker_id BIGINT UNSIGNED NOT NULL,

    proof_stage ENUM('BEFORE','AFTER') NOT NULL,
    revision_number INT UNSIGNED NOT NULL,
    previous_proof_id BIGINT UNSIGNED NULL,

    gas_percentage DECIMAL(7,4) NOT NULL,
    delivered_quantity_kg DECIMAL(18,6) NULL,
    quantity_source_ref VARCHAR(255) NULL,

    reading_source ENUM(
        'SENSOR','MANUAL'
    ) NOT NULL,

    sensor_sample_ref VARCHAR(255) NULL,
    observed_at DATETIME(6) NOT NULL,
    submitted_at DATETIME(6) NOT NULL,
    submitted_by_user_id BIGINT UNSIGNED NOT NULL,

    request_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    request_fingerprint BINARY(32) NOT NULL,

    UNIQUE KEY uq_gfp_revision (
        session_id, proof_stage, revision_number
    ),

    UNIQUE KEY uq_gfp_identity (
        id, session_id, proof_stage
    ),

    UNIQUE KEY uq_gfp_request (
        submitted_by_user_id, request_id
    ),

    UNIQUE KEY uq_gfp_successor (
        previous_proof_id
    ),

    CONSTRAINT fk_gfp_session
        FOREIGN KEY (
            session_id, task_id, driver_worker_id
        )
        REFERENCES gas_filling_sessions (
            id, task_id, driver_worker_id
        ),

    CONSTRAINT fk_gfp_submitter
        FOREIGN KEY (submitted_by_user_id)
        REFERENCES users(id),

    CONSTRAINT fk_gfp_previous
        FOREIGN KEY (
            previous_proof_id, session_id, proof_stage
        )
        REFERENCES gas_filling_proofs (
            id, session_id, proof_stage
        ),

    CONSTRAINT chk_gfp_percentage
        CHECK (
            gas_percentage >= 0
            AND gas_percentage <= 100
        ),

    CONSTRAINT chk_gfp_revision
        CHECK (
            (
                revision_number = 1
                AND previous_proof_id IS NULL
            )
            OR
            (
                revision_number > 1
                AND previous_proof_id IS NOT NULL
            )
        ),

    CONSTRAINT chk_gfp_quantity
        CHECK (
            (
                delivered_quantity_kg IS NULL
                AND quantity_source_ref IS NULL
            )
            OR
            (
                proof_stage = 'AFTER'
                AND delivered_quantity_kg IS NOT NULL
                AND delivered_quantity_kg >= 0
                AND quantity_source_ref IS NOT NULL
                AND CHAR_LENGTH(quantity_source_ref) > 0
            )
        ),

    CONSTRAINT chk_gfp_sensor
        CHECK (
            (
                reading_source = 'SENSOR'
                AND sensor_sample_ref IS NOT NULL
                AND CHAR_LENGTH(sensor_sample_ref) > 0
            )
            OR
            (
                reading_source = 'MANUAL'
                AND sensor_sample_ref IS NULL
            )
        ),

    CONSTRAINT chk_gfp_time
        CHECK (submitted_at >= observed_at),

    CONSTRAINT chk_gfp_request
        CHECK (CHAR_LENGTH(request_id) > 0),

    INDEX idx_gfp_task_history (
        task_id, submitted_at
    )

) ENGINE=InnoDB;

-- TABLE: gas_filling_photos
-- Purpose: Gas filling photos records and associated relationships.
CREATE TABLE gas_filling_photos (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    proof_id BIGINT UNSIGNED NOT NULL,
    photo_number INT UNSIGNED NOT NULL,

    storage_key VARCHAR(255)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    content_sha256 BINARY(32) NOT NULL,
    file_size_bytes BIGINT UNSIGNED NOT NULL,

    content_type ENUM(
        'image/jpeg',
        'image/png',
        'image/webp'
    ) NOT NULL,

    captured_at DATETIME(6) NULL,
    stored_at DATETIME(6) NOT NULL,
    verified_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_gfphoto_number (
        proof_id, photo_number
    ),

    UNIQUE KEY uq_gfphoto_storage (
        storage_key
    ),

    CONSTRAINT fk_gfphoto_proof
        FOREIGN KEY (proof_id)
        REFERENCES gas_filling_proofs(id),

    CONSTRAINT chk_gfphoto_number
        CHECK (photo_number > 0),

    CONSTRAINT chk_gfphoto_size
        CHECK (file_size_bytes > 0),

    CONSTRAINT chk_gfphoto_key
        CHECK (CHAR_LENGTH(storage_key) > 0),

    CONSTRAINT chk_gfphoto_time
        CHECK (
            verified_at >= stored_at
            AND (
                captured_at IS NULL
                OR captured_at <= stored_at
            )
        )

) ENGINE=InnoDB;

-- TABLE: gas_filling_monitor_state
-- Purpose: Gas filling monitoring state.
CREATE TABLE gas_filling_monitor_state (
    session_id BIGINT UNSIGNED PRIMARY KEY,
    task_id BIGINT UNSIGNED NOT NULL,

    monitor_status ENUM(
        'WAITING',
        'RISING',
        'STABILIZING',
        'CONFIRMATION_REQUIRED',
        'SUSPENDED',
        'CLOSED'
    ) NOT NULL DEFAULT 'WAITING',

    last_sample_ref VARCHAR(255) NULL,
    last_sample_at DATETIME(6) NULL,
    last_percentage DECIMAL(7,4) NULL,

    stable_reference_percentage DECIMAL(7,4) NULL,
    stable_since DATETIME(6) NULL,

    stable_seconds INT UNSIGNED NOT NULL DEFAULT 0,

    stability_required_seconds INT UNSIGNED
        NOT NULL DEFAULT 120,

    tolerance_percentage DECIMAL(7,4) NULL,
    max_sample_gap_seconds INT UNSIGNED NULL,

    confirmation_requested_at DATETIME(6) NULL,

    revision BIGINT UNSIGNED NOT NULL DEFAULT 1,
    updated_at DATETIME(6) NOT NULL,

    CONSTRAINT fk_gfm_session
        FOREIGN KEY (session_id, task_id)
        REFERENCES gas_filling_sessions(id, task_id),

    CONSTRAINT chk_gfm_percentage
        CHECK (
            last_percentage IS NULL
            OR last_percentage BETWEEN 0 AND 100
        ),

    CONSTRAINT chk_gfm_reference
        CHECK (
            stable_reference_percentage IS NULL
            OR stable_reference_percentage
                BETWEEN 0 AND 100
        ),

    CONSTRAINT chk_gfm_duration
        CHECK (
            stability_required_seconds = 120
            AND stable_seconds <= 120
        ),

    CONSTRAINT chk_gfm_tolerance
        CHECK (
            tolerance_percentage IS NULL
            OR (
                tolerance_percentage > 0
                AND tolerance_percentage <= 100
            )
        ),

    CONSTRAINT chk_gfm_gap
        CHECK (
            max_sample_gap_seconds IS NULL
            OR max_sample_gap_seconds > 0
        ),

    CONSTRAINT chk_gfm_sample
        CHECK (
            (
                last_sample_ref IS NULL
                AND last_sample_at IS NULL
                AND last_percentage IS NULL
            )
            OR
            (
                last_sample_ref IS NOT NULL
                AND last_sample_at IS NOT NULL
                AND last_percentage IS NOT NULL
            )
        ),

    CONSTRAINT chk_gfm_stability
        CHECK (
            stable_seconds = 0
            OR (
                stable_since IS NOT NULL
                AND last_sample_at IS NOT NULL
                AND stable_reference_percentage
                    IS NOT NULL
                AND last_sample_at >= stable_since
                AND tolerance_percentage IS NOT NULL
                AND max_sample_gap_seconds IS NOT NULL
            )
        ),

    CONSTRAINT chk_gfm_confirmation
        CHECK (
            monitor_status <> 'CONFIRMATION_REQUIRED'
            OR (
                stable_seconds = 120
                AND confirmation_requested_at IS NOT NULL
                AND last_sample_at IS NOT NULL
                AND confirmation_requested_at >= last_sample_at
            )
        ),

    CONSTRAINT chk_gfm_revision
        CHECK (revision > 0),

    INDEX idx_gfm_scheduler (
        monitor_status, updated_at
    )

) ENGINE=InnoDB;

ALTER TABLE gas_filling_proofs
    ADD UNIQUE KEY uq_gfp_task_identity (
        id, task_id
    );

-- TABLE: task_evidence_snapshots
-- Purpose: Task evidence snapshots records and associated relationships.
CREATE TABLE task_evidence_snapshots (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_id BIGINT UNSIGNED NOT NULL,
    revision_number INT UNSIGNED NOT NULL,

    evidence_sha256 BINARY(32) NOT NULL,

    created_by_user_id BIGINT UNSIGNED NOT NULL,
    created_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_tes_revision (
        task_id, revision_number
    ),

    UNIQUE KEY uq_tes_identity (
        id, task_id
    ),

    CONSTRAINT fk_tes_task
        FOREIGN KEY (task_id)
        REFERENCES tasks(id),

    CONSTRAINT fk_tes_creator
        FOREIGN KEY (created_by_user_id)
        REFERENCES users(id),

    CONSTRAINT chk_tes_revision
        CHECK (revision_number > 0)

) ENGINE=InnoDB;

-- TABLE: task_evidence_snapshot_proofs
-- Purpose: Task evidence snapshot proofs records and associated relationships.
CREATE TABLE task_evidence_snapshot_proofs (
    snapshot_id BIGINT UNSIGNED NOT NULL,
    task_id BIGINT UNSIGNED NOT NULL,
    proof_id BIGINT UNSIGNED NOT NULL,

    PRIMARY KEY (snapshot_id, proof_id),

    CONSTRAINT fk_tesp_snapshot
        FOREIGN KEY (snapshot_id, task_id)
        REFERENCES task_evidence_snapshots(id, task_id),

    CONSTRAINT fk_tesp_proof
        FOREIGN KEY (proof_id, task_id)
        REFERENCES gas_filling_proofs(id, task_id)

) ENGINE=InnoDB;

-- TABLE: task_approvals
-- Purpose: Task approvals records and associated relationships.
CREATE TABLE task_approvals (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_id BIGINT UNSIGNED NOT NULL,
    snapshot_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,

    approval_stage ENUM(
        'VENDOR',
        'ADMIN'
    ) NOT NULL,

    decision ENUM(
        'APPROVED',
        'REJECTED'
    ) NOT NULL,

    actor_user_id BIGINT UNSIGNED NOT NULL,

    vendor_approval_id BIGINT UNSIGNED NULL,

    reason VARCHAR(1000) NULL,

    request_id VARCHAR(128)
        CHARACTER SET ascii
        COLLATE ascii_bin NOT NULL,

    request_fingerprint BINARY(32) NOT NULL,

    decided_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_tap_snapshot_stage (
        snapshot_id, approval_stage
    ),

    UNIQUE KEY uq_tap_identity (
        id, task_id, snapshot_id
    ),

    UNIQUE KEY uq_tap_request (
        actor_user_id, request_id
    ),

    CONSTRAINT fk_tap_task_vendor
        FOREIGN KEY (task_id, vendor_id)
        REFERENCES tasks(id, vendor_id),

    CONSTRAINT fk_tap_snapshot
        FOREIGN KEY (snapshot_id, task_id)
        REFERENCES task_evidence_snapshots(id, task_id),

    CONSTRAINT fk_tap_actor
        FOREIGN KEY (actor_user_id)
        REFERENCES users(id),

    CONSTRAINT fk_tap_vendor_approval
        FOREIGN KEY (
            vendor_approval_id,
            task_id,
            snapshot_id
        )
        REFERENCES task_approvals (
            id, task_id, snapshot_id
        ),

    CONSTRAINT chk_tap_stage
        CHECK (
            (
                approval_stage = 'VENDOR'
                AND vendor_approval_id IS NULL
            )
            OR
            (
                approval_stage = 'ADMIN'
                AND vendor_approval_id IS NOT NULL
            )
        ),

    CONSTRAINT chk_tap_reason
        CHECK (
            decision <> 'REJECTED'
            OR (
                reason IS NOT NULL
                AND CHAR_LENGTH(TRIM(reason)) > 0
            )
        ),

    CONSTRAINT chk_tap_request
        CHECK (CHAR_LENGTH(request_id) > 0),

    INDEX idx_tap_task_history (
        task_id, decided_at
    )

) ENGINE=InnoDB;

-- TABLE: service_task_details
-- Purpose: Service task details records and associated relationships.
CREATE TABLE service_task_details (
    task_id BIGINT UNSIGNED PRIMARY KEY,
    vendor_id BIGINT UNSIGNED NOT NULL,

    service_description VARCHAR(2000) NOT NULL,

    service_status ENUM(
        'OPEN',
        'IN_PROGRESS',
        'EVIDENCE_REVIEW',
        'COMPLETED',
        'CANCELLED'
    ) NOT NULL DEFAULT 'OPEN',

    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    closed_at DATETIME(6) NULL,

    CONSTRAINT fk_std_task_vendor
        FOREIGN KEY (task_id, vendor_id)
        REFERENCES tasks(id, vendor_id),

    CONSTRAINT chk_std_description
        CHECK (
            CHAR_LENGTH(TRIM(service_description)) > 0
        ),

    CONSTRAINT chk_std_time
        CHECK (updated_at >= created_at),

    CONSTRAINT chk_std_closed
        CHECK (
            (
                service_status IN (
                    'COMPLETED','CANCELLED'
                )
                AND closed_at IS NOT NULL
                AND closed_at >= created_at
            )
            OR
            (
                service_status NOT IN (
                    'COMPLETED','CANCELLED'
                )
                AND closed_at IS NULL
            )
        ),

    INDEX idx_std_vendor_status (
        vendor_id, service_status
    )

) ENGINE=InnoDB;

-- TABLE: service_task_proofs
-- Purpose: Service task proofs records and associated relationships.
CREATE TABLE service_task_proofs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_id BIGINT UNSIGNED NOT NULL,
    assignment_id BIGINT UNSIGNED NOT NULL,
    technician_worker_id BIGINT UNSIGNED NOT NULL,

    revision_number INT UNSIGNED NOT NULL,

    work_summary VARCHAR(4000) NOT NULL,
    evidence_sha256 BINARY(32) NOT NULL,

    submitted_by_user_id BIGINT UNSIGNED NOT NULL,
    submitted_at DATETIME(6) NOT NULL,

    request_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    request_fingerprint BINARY(32) NOT NULL,

    UNIQUE KEY uq_stp_revision (
        assignment_id, revision_number
    ),

    UNIQUE KEY uq_stp_identity (
        id, task_id
    ),

    UNIQUE KEY uq_stp_request (
        submitted_by_user_id, request_id
    ),

    CONSTRAINT fk_stp_service
        FOREIGN KEY (task_id)
        REFERENCES service_task_details(task_id),

    CONSTRAINT fk_stp_assignment
        FOREIGN KEY (
            assignment_id,
            task_id,
            technician_worker_id
        )
        REFERENCES task_assignments (
            id, task_id, worker_id
        ),

    CONSTRAINT fk_stp_submitter
        FOREIGN KEY (submitted_by_user_id)
        REFERENCES users(id),

    CONSTRAINT chk_stp_revision
        CHECK (revision_number > 0),

    CONSTRAINT chk_stp_summary
        CHECK (
            CHAR_LENGTH(TRIM(work_summary)) > 0
        ),

    CONSTRAINT chk_stp_request
        CHECK (CHAR_LENGTH(request_id) > 0)

) ENGINE=InnoDB;

-- TABLE: invoices
-- Purpose: Invoices records and associated relationships.
CREATE TABLE invoices (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    public_reference VARCHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    task_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,
    customer_id BIGINT UNSIGNED NOT NULL,
    final_approval_id BIGINT UNSIGNED NOT NULL,
    snapshot_id BIGINT UNSIGNED NOT NULL,

    invoice_type ENUM('GAS','SERVICE') NOT NULL,
    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    issuer_snapshot JSON NOT NULL,
    recipient_snapshot JSON NOT NULL,
    pricing_snapshot JSON NOT NULL,

    subtotal DECIMAL(20,4) NOT NULL,
    tax_total DECIMAL(20,4) NOT NULL DEFAULT 0,
    grand_total DECIMAL(20,4) NOT NULL,

    invoice_status ENUM(
        'DRAFT','ISSUED','VOID'
    ) NOT NULL DEFAULT 'DRAFT',

    created_at DATETIME(6) NOT NULL,
    issued_at DATETIME(6) NULL,
    voided_at DATETIME(6) NULL,
    void_reason VARCHAR(1000) NULL,

    UNIQUE KEY uq_invoice_reference (public_reference),
    UNIQUE KEY uq_invoice_task (task_id),
    UNIQUE KEY uq_invoice_identity (id, currency),
    UNIQUE KEY uq_invoice_vendor_currency (
        id, vendor_id, currency
    ),

    FOREIGN KEY (task_id, vendor_id)
        REFERENCES tasks(id, vendor_id),

    FOREIGN KEY (customer_id)
        REFERENCES customers(id),

    FOREIGN KEY (
        final_approval_id, task_id, snapshot_id
    )
        REFERENCES task_approvals(
            id, task_id, snapshot_id
        ),

    CHECK (subtotal >= 0),
    CHECK (tax_total >= 0),
    CHECK (grand_total = subtotal + tax_total),

    CHECK (
        (invoice_status = 'DRAFT'
         AND issued_at IS NULL
         AND voided_at IS NULL
         AND void_reason IS NULL)
        OR
        (invoice_status = 'ISSUED'
         AND issued_at IS NOT NULL
         AND issued_at >= created_at
         AND voided_at IS NULL
         AND void_reason IS NULL)
        OR
        (invoice_status = 'VOID'
         AND issued_at IS NOT NULL
         AND issued_at >= created_at
         AND voided_at IS NOT NULL
         AND voided_at >= issued_at
         AND void_reason IS NOT NULL
         AND CHAR_LENGTH(TRIM(void_reason)) > 0)
    ),

    INDEX idx_invoice_customer (
        customer_id, invoice_status, created_at
    )
) ENGINE=InnoDB;

-- TABLE: invoice_items
-- Purpose: Invoice items records and associated relationships.
CREATE TABLE invoice_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    invoice_id BIGINT UNSIGNED NOT NULL,
    line_number INT UNSIGNED NOT NULL,

    description VARCHAR(1000) NOT NULL,
    quantity DECIMAL(20,6) NOT NULL,
    unit_code VARCHAR(32) NOT NULL,
    unit_price DECIMAL(20,6) NOT NULL,
    line_amount DECIMAL(20,4) NOT NULL,

    source_details JSON NULL,

    UNIQUE KEY uq_invoice_line (
        invoice_id, line_number
    ),

    UNIQUE KEY uq_invoice_item_identity (
        id, invoice_id
    ),

    FOREIGN KEY (invoice_id)
        REFERENCES invoices(id),

    CHECK (line_number > 0),
    CHECK (quantity > 0),
    CHECK (unit_price >= 0),
    CHECK (line_amount >= 0)
) ENGINE=InnoDB;

-- TABLE: invoice_tax_items
-- Purpose: Invoice tax items records and associated relationships.
CREATE TABLE invoice_tax_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    invoice_id BIGINT UNSIGNED NOT NULL,
    invoice_item_id BIGINT UNSIGNED NOT NULL,

    tax_code VARCHAR(32) NOT NULL,
    tax_rate DECIMAL(9,6) NOT NULL,
    taxable_amount DECIMAL(20,4) NOT NULL,
    tax_amount DECIMAL(20,4) NOT NULL,

    UNIQUE KEY uq_invoice_item_tax (
        invoice_item_id, tax_code
    ),

    FOREIGN KEY (invoice_item_id, invoice_id)
        REFERENCES invoice_items(id, invoice_id),

    CHECK (tax_rate BETWEEN 0 AND 100),
    CHECK (taxable_amount >= 0),
    CHECK (tax_amount >= 0)
) ENGINE=InnoDB;

-- TABLE: invoice_adjustments
-- Purpose: Invoice adjustments records and associated relationships.
CREATE TABLE invoice_adjustments (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    invoice_id BIGINT UNSIGNED NOT NULL,

    public_reference VARCHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    adjustment_type ENUM(
        'CREDIT_NOTE','DEBIT_NOTE'
    ) NOT NULL,

    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    base_amount DECIMAL(20,4) NOT NULL,
    tax_amount DECIMAL(20,4) NOT NULL,
    total_amount DECIMAL(20,4) NOT NULL,

    reason VARCHAR(1000) NOT NULL,
    authorized_by_user_id BIGINT UNSIGNED NOT NULL,
    created_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_adjustment_reference (
        public_reference
    ),

    FOREIGN KEY (invoice_id, currency)
        REFERENCES invoices(id, currency),

    FOREIGN KEY (authorized_by_user_id)
        REFERENCES users(id),

    CHECK (base_amount >= 0),
    CHECK (tax_amount >= 0),
    CHECK (total_amount > 0),
    CHECK (total_amount = base_amount + tax_amount),
    CHECK (CHAR_LENGTH(TRIM(reason)) > 0)
) ENGINE=InnoDB;

-- TABLE: payments
-- Purpose: Payments records and associated relationships.
CREATE TABLE payments (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    customer_id BIGINT UNSIGNED NOT NULL,

    public_reference VARCHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    payment_method ENUM(
        'UPI','BANK_TRANSFER','CARD','CASH','OTHER'
    ) NOT NULL,

    provider_code VARCHAR(64) NOT NULL,
    external_reference VARCHAR(191)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    amount DECIMAL(20,4) NOT NULL,

    payment_status ENUM(
        'PENDING','VERIFIED','FAILED','REVERSED'
    ) NOT NULL DEFAULT 'PENDING',

    created_at DATETIME(6) NOT NULL,
    verified_at DATETIME(6) NULL,

    UNIQUE KEY uq_payment_reference (
        public_reference
    ),

    UNIQUE KEY uq_payment_external (
        provider_code, external_reference
    ),

    UNIQUE KEY uq_payment_identity (
        id, currency
    ),

    FOREIGN KEY (customer_id)
        REFERENCES customers(id),

    CHECK (amount > 0),

    CHECK (
        payment_status <> 'VERIFIED'
        OR (
            verified_at IS NOT NULL
            AND verified_at >= created_at
        )
    ),

    INDEX idx_payment_customer (
        customer_id, payment_status, created_at
    )
) ENGINE=InnoDB;

-- TABLE: payment_allocations
-- Purpose: Payment allocations records and associated relationships.
CREATE TABLE payment_allocations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    payment_id BIGINT UNSIGNED NOT NULL,
    invoice_id BIGINT UNSIGNED NOT NULL,

    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    amount DECIMAL(20,4) NOT NULL,

    allocated_by_user_id BIGINT UNSIGNED NOT NULL,

    request_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    request_fingerprint BINARY(32) NOT NULL,

    allocated_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_payment_allocation_request (
        allocated_by_user_id, request_id
    ),

    FOREIGN KEY (payment_id, currency)
        REFERENCES payments(id, currency),

    FOREIGN KEY (invoice_id, currency)
        REFERENCES invoices(id, currency),

    FOREIGN KEY (allocated_by_user_id)
        REFERENCES users(id),

    CHECK (amount > 0),

    INDEX idx_allocation_invoice (
        invoice_id, allocated_at
    )
) ENGINE=InnoDB;

-- TABLE: payment_events
-- Purpose: Payment events records and associated relationships.
CREATE TABLE payment_events (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    payment_id BIGINT UNSIGNED NOT NULL,

    event_type ENUM(
        'CREATED','VERIFIED','FAILED',
        'REVERSED','RECONCILED',
        'ALLOCATED','REFUNDED'
    ) NOT NULL,

    actor_user_id BIGINT UNSIGNED NULL,
    event_details JSON NULL,
    created_at DATETIME(6) NOT NULL,

    FOREIGN KEY (payment_id)
        REFERENCES payments(id),

    FOREIGN KEY (actor_user_id)
        REFERENCES users(id),

    INDEX idx_payment_event_history (
        payment_id, created_at, id
    )
) ENGINE=InnoDB;

-- TABLE: payment_refunds
-- Purpose: Payment refunds records and associated relationships.
CREATE TABLE payment_refunds (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    payment_id BIGINT UNSIGNED NOT NULL,

    public_reference VARCHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    amount DECIMAL(20,4) NOT NULL,

    refund_status ENUM(
        'REQUESTED','APPROVED','PROCESSING',
        'COMPLETED','FAILED','CANCELLED',
        'OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'REQUESTED',

    reason VARCHAR(1000) NOT NULL,

    requested_by_user_id BIGINT UNSIGNED NOT NULL,
    approved_by_user_id BIGINT UNSIGNED NULL,

    request_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    request_fingerprint BINARY(32) NOT NULL,

    provider_code VARCHAR(64) NULL,
    external_reference VARCHAR(191)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    requested_at DATETIME(6) NOT NULL,
    approved_at DATETIME(6) NULL,
    completed_at DATETIME(6) NULL,

    UNIQUE KEY uq_refund_reference (
        public_reference
    ),

    UNIQUE KEY uq_refund_external (
        provider_code, external_reference
    ),

    UNIQUE KEY uq_refund_request (
        requested_by_user_id, request_id
    ),

    FOREIGN KEY (payment_id, currency)
        REFERENCES payments(id, currency),

    FOREIGN KEY (requested_by_user_id)
        REFERENCES users(id),

    FOREIGN KEY (approved_by_user_id)
        REFERENCES users(id),

    CHECK (amount > 0),
    CHECK (CHAR_LENGTH(TRIM(reason)) > 0),

    CHECK (
        (approved_at IS NULL
         AND approved_by_user_id IS NULL)
        OR
        (approved_at IS NOT NULL
         AND approved_by_user_id IS NOT NULL
         AND approved_at >= requested_at)
    ),

    CHECK (
        refund_status NOT IN (
            'APPROVED','PROCESSING',
            'COMPLETED','OUTCOME_UNKNOWN'
        )
        OR approved_at IS NOT NULL
    ),

    CHECK (
        (refund_status = 'COMPLETED'
         AND completed_at IS NOT NULL
         AND approved_at IS NOT NULL
         AND completed_at >= approved_at)
        OR
        (refund_status <> 'COMPLETED'
         AND completed_at IS NULL)
    ),

    INDEX idx_refund_payment (
        payment_id, refund_status
    )
) ENGINE=InnoDB;

-- TABLE: vendor_payouts
-- Purpose: Vendor payouts records and associated relationships.
CREATE TABLE vendor_payouts (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    vendor_id BIGINT UNSIGNED NOT NULL,

    public_reference VARCHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    gross_amount DECIMAL(20,4) NOT NULL,
    commission_amount DECIMAL(20,4) NOT NULL DEFAULT 0,
    deduction_amount DECIMAL(20,4) NOT NULL DEFAULT 0,
    net_amount DECIMAL(20,4) NOT NULL,

    payout_status ENUM(
        'DRAFT','APPROVED','PROCESSING',
        'PAID','FAILED','CANCELLED',
        'OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'DRAFT',

    created_by_user_id BIGINT UNSIGNED NOT NULL,
    approved_by_user_id BIGINT UNSIGNED NULL,

    created_at DATETIME(6) NOT NULL,
    approved_at DATETIME(6) NULL,
    paid_at DATETIME(6) NULL,

    UNIQUE KEY uq_payout_reference (
        public_reference
    ),

    UNIQUE KEY uq_payout_identity (
        id, vendor_id, currency
    ),

    FOREIGN KEY (vendor_id)
        REFERENCES vendors(id),

    FOREIGN KEY (created_by_user_id)
        REFERENCES users(id),

    FOREIGN KEY (approved_by_user_id)
        REFERENCES users(id),

    CHECK (gross_amount > 0),
    CHECK (commission_amount = 0),
    CHECK (deduction_amount >= 0),
    CHECK (deduction_amount <= gross_amount),
    CHECK (net_amount = gross_amount - deduction_amount),
    CHECK (net_amount >= 0),

    CHECK (
        (approved_at IS NULL
         AND approved_by_user_id IS NULL)
        OR
        (approved_at IS NOT NULL
         AND approved_by_user_id IS NOT NULL
         AND approved_at >= created_at)
    ),

    CHECK (
        payout_status NOT IN (
            'APPROVED','PROCESSING',
            'PAID','OUTCOME_UNKNOWN'
        )
        OR approved_at IS NOT NULL
    ),

    CHECK (
        (payout_status = 'PAID'
         AND paid_at IS NOT NULL
         AND approved_at IS NOT NULL
         AND paid_at >= approved_at)
        OR
        (payout_status <> 'PAID'
         AND paid_at IS NULL)
    ),

    INDEX idx_payout_vendor (
        vendor_id, payout_status, created_at
    )
) ENGINE=InnoDB;

-- TABLE: vendor_payout_attempts
-- Purpose: Vendor payout attempts records and associated relationships.
CREATE TABLE vendor_payout_attempts (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    payout_id BIGINT UNSIGNED NOT NULL,
    attempt_number INT UNSIGNED NOT NULL,

    provider_code VARCHAR(64) NOT NULL,

    idempotency_key VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    external_reference VARCHAR(191)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    attempt_status ENUM(
        'PREPARED','SUBMITTED','SUCCEEDED',
        'FAILED','OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'PREPARED',

    created_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NULL,

    active_payout_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status IN (
                'PREPARED','SUBMITTED','OUTCOME_UNKNOWN'
            )
            THEN payout_id ELSE NULL END
        ) STORED,

    UNIQUE KEY uq_payout_active_attempt (
        active_payout_id
    ),

    UNIQUE KEY uq_payout_attempt (
        payout_id, attempt_number
    ),

    UNIQUE KEY uq_payout_idempotency (
        provider_code, idempotency_key
    ),

    UNIQUE KEY uq_payout_external (
        provider_code, external_reference
    ),

    FOREIGN KEY (payout_id)
        REFERENCES vendor_payouts(id),

    CHECK (attempt_number > 0),

    CHECK (
        (attempt_status IN ('SUCCEEDED','FAILED')
         AND finished_at IS NOT NULL
         AND finished_at >= created_at)
        OR
        (attempt_status NOT IN ('SUCCEEDED','FAILED')
         AND finished_at IS NULL)
    )
) ENGINE=InnoDB;

-- TABLE: vendor_payout_events
-- Purpose: Vendor payout events records and associated relationships.
CREATE TABLE vendor_payout_events (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    payout_id BIGINT UNSIGNED NOT NULL,

    event_type ENUM(
        'CREATED','APPROVED','SUBMITTED',
        'PAID','FAILED','CANCELLED',
        'RECONCILED','OUTCOME_UNKNOWN'
    ) NOT NULL,

    actor_user_id BIGINT UNSIGNED NULL,
    event_details JSON NULL,
    created_at DATETIME(6) NOT NULL,

    FOREIGN KEY (payout_id)
        REFERENCES vendor_payouts(id),

    FOREIGN KEY (actor_user_id)
        REFERENCES users(id),

    INDEX idx_payout_event_history (
        payout_id, created_at, id
    )
) ENGINE=InnoDB;

-- TABLE: notification_endpoints
-- Purpose: Notification endpoints records and associated relationships.
CREATE TABLE notification_endpoints (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    user_id BIGINT UNSIGNED NOT NULL,

    channel ENUM(
        'PUSH','EMAIL','SMS','IN_APP'
    ) NOT NULL,

    endpoint_digest BINARY(32) NOT NULL,

    endpoint_secret_ref VARCHAR(255)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    endpoint_status ENUM(
        'ACTIVE','DISABLED','REVOKED'
    ) NOT NULL DEFAULT 'ACTIVE',

    verified_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    revoked_at DATETIME(6) NULL,

    active_endpoint_digest BINARY(32)
        GENERATED ALWAYS AS (
            CASE WHEN endpoint_status = 'ACTIVE'
                THEN endpoint_digest
                ELSE NULL
            END
        ) STORED,

    UNIQUE KEY uq_ne_active_endpoint (
        channel, active_endpoint_digest
    ),

    UNIQUE KEY uq_ne_identity (
        id, user_id
    ),

    FOREIGN KEY (user_id)
        REFERENCES users(id),

    CHECK (updated_at >= created_at),

    CHECK (
        verified_at IS NULL
        OR verified_at >= created_at
    ),

    CHECK (
        (endpoint_status = 'REVOKED'
         AND revoked_at IS NOT NULL
         AND revoked_at >= created_at)
        OR
        (endpoint_status <> 'REVOKED'
         AND revoked_at IS NULL)
    ),

    INDEX idx_ne_user_status (
        user_id, endpoint_status, channel
    )

) ENGINE=InnoDB;

ALTER TABLE task_notification_outbox
    ADD UNIQUE KEY uq_tno_recipient_identity (
        id, recipient_user_id
    );

-- TABLE: notification_deliveries
-- Purpose: Notification deliveries records and associated relationships.
CREATE TABLE notification_deliveries (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    outbox_id BIGINT UNSIGNED NOT NULL,
    endpoint_id BIGINT UNSIGNED NOT NULL,
    recipient_user_id BIGINT UNSIGNED NOT NULL,

    delivery_status ENUM(
        'PENDING','PROCESSING','DELIVERED',
        'RETRY_WAIT','SUPPRESSED','DEAD_LETTER',
        'OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'PENDING',

    provider_code VARCHAR(64) NULL,

    provider_reference VARCHAR(191)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    idempotency_key VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    attempt_count INT UNSIGNED NOT NULL DEFAULT 0,
    max_attempts INT UNSIGNED NOT NULL,

    created_at DATETIME(6) NOT NULL,
    next_attempt_at DATETIME(6) NULL,
    expires_at DATETIME(6) NOT NULL,

    lease_token BINARY(32) NULL,
    lease_expires_at DATETIME(6) NULL,

    delivered_at DATETIME(6) NULL,
    closed_at DATETIME(6) NULL,

    last_error_code VARCHAR(100) NULL,

    UNIQUE KEY uq_nd_endpoint (
        outbox_id, endpoint_id
    ),

    UNIQUE KEY uq_nd_idempotency (
        idempotency_key
    ),

    UNIQUE KEY uq_nd_provider_reference (
        provider_code, provider_reference
    ),

    FOREIGN KEY (outbox_id, recipient_user_id)
        REFERENCES task_notification_outbox(
            id, recipient_user_id
        ),

    FOREIGN KEY (endpoint_id, recipient_user_id)
        REFERENCES notification_endpoints(
            id, user_id
        ),

    CHECK (max_attempts > 0),
    CHECK (attempt_count <= max_attempts),
    CHECK (expires_at > created_at),

    CHECK (
        next_attempt_at IS NULL
        OR (
            next_attempt_at >= created_at
            AND next_attempt_at < expires_at
        )
    ),

    CHECK (
        (delivery_status = 'PROCESSING'
         AND lease_token IS NOT NULL
         AND lease_expires_at IS NOT NULL)
        OR
        (delivery_status <> 'PROCESSING'
         AND lease_token IS NULL
         AND lease_expires_at IS NULL)
    ),

    CHECK (
        (delivery_status = 'DELIVERED'
         AND delivered_at IS NOT NULL
         AND closed_at IS NOT NULL
         AND delivered_at >= created_at
         AND closed_at >= delivered_at)
        OR
        (delivery_status <> 'DELIVERED'
         AND delivered_at IS NULL)
    ),

    CHECK (
        (delivery_status IN (
            'DELIVERED','SUPPRESSED','DEAD_LETTER'
         )
         AND closed_at IS NOT NULL
         AND closed_at >= created_at)
        OR
        (delivery_status NOT IN (
            'DELIVERED','SUPPRESSED','DEAD_LETTER'
         )
         AND closed_at IS NULL)
    ),

    INDEX idx_nd_dispatch (
        delivery_status, next_attempt_at, id
    ),

    INDEX idx_nd_lease (
        delivery_status, lease_expires_at
    )

) ENGINE=InnoDB;

-- TABLE: background_jobs
-- Purpose: Background jobs records and associated relationships.
CREATE TABLE background_jobs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    job_type ENUM(
        'FILLING_MONITOR',
        'OFFER_EXPIRY',
        'AUTHORIZATION_EXPIRY',
        'NOTIFICATION_DISPATCH',
        'NOTIFICATION_RECONCILIATION',
        'PAYMENT_RECONCILIATION',
        'PAYOUT_RECONCILIATION',
        'REFUND_RECONCILIATION'
    ) NOT NULL,

    task_id BIGINT UNSIGNED NULL,

    deduplication_key VARCHAR(191)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    payload JSON NOT NULL,

    job_status ENUM(
        'PENDING','RUNNING','RETRY_WAIT',
        'SUCCEEDED','FAILED','CANCELLED',
        'OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'PENDING',

    priority SMALLINT UNSIGNED NOT NULL DEFAULT 100,

    attempt_count INT UNSIGNED NOT NULL DEFAULT 0,
    max_attempts INT UNSIGNED NOT NULL,

    lease_token BINARY(32) NULL,
    lease_expires_at DATETIME(6) NULL,

    fencing_version BIGINT UNSIGNED NOT NULL DEFAULT 0,

    created_at DATETIME(6) NOT NULL,
    available_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NULL,

    last_error_code VARCHAR(100) NULL,

    UNIQUE KEY uq_bj_deduplication (
        job_type, deduplication_key
    ),

    FOREIGN KEY (task_id)
        REFERENCES tasks(id),

    CHECK (max_attempts > 0),
    CHECK (attempt_count <= max_attempts),
    CHECK (available_at >= created_at),
    CHECK (updated_at >= created_at),

    CHECK (
        (job_status = 'RUNNING'
         AND lease_token IS NOT NULL
         AND lease_expires_at IS NOT NULL
         AND fencing_version > 0)
        OR
        (job_status <> 'RUNNING'
         AND lease_token IS NULL
         AND lease_expires_at IS NULL)
    ),

    CHECK (
        (job_status IN (
            'SUCCEEDED','FAILED','CANCELLED'
         )
         AND finished_at IS NOT NULL
         AND finished_at >= created_at)
        OR
        (job_status NOT IN (
            'SUCCEEDED','FAILED','CANCELLED'
         )
         AND finished_at IS NULL)
    ),

    INDEX idx_bj_dispatch (
        job_status, available_at, priority, id
    ),

    INDEX idx_bj_expired_lease (
        job_status, lease_expires_at
    ),

    INDEX idx_bj_task (
        task_id, job_type, job_status
    )

) ENGINE=InnoDB;

-- TABLE: background_job_attempts
-- Purpose: Background job attempts records and associated relationships.
CREATE TABLE background_job_attempts (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    job_id BIGINT UNSIGNED NOT NULL,
    attempt_number INT UNSIGNED NOT NULL,
    fencing_version BIGINT UNSIGNED NOT NULL,

    worker_reference VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    attempt_status ENUM(
        'RUNNING','SUCCEEDED','FAILED',
        'LEASE_EXPIRED','OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'RUNNING',

    started_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NULL,

    error_code VARCHAR(100) NULL,
    result_digest BINARY(32) NULL,

    active_job_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status IN (
                'RUNNING','OUTCOME_UNKNOWN'
            )
            THEN job_id ELSE NULL END
        ) STORED,

    UNIQUE KEY uq_bja_attempt (
        job_id, attempt_number
    ),

    UNIQUE KEY uq_bja_fencing (
        job_id, fencing_version
    ),

    UNIQUE KEY uq_bja_active (
        active_job_id
    ),

    FOREIGN KEY (job_id)
        REFERENCES background_jobs(id),

    CHECK (attempt_number > 0),
    CHECK (fencing_version > 0),

    CHECK (
        (attempt_status IN (
            'SUCCEEDED','FAILED','LEASE_EXPIRED'
         )
         AND finished_at IS NOT NULL
         AND finished_at >= started_at)
        OR
        (attempt_status IN (
            'RUNNING','OUTCOME_UNKNOWN'
         )
         AND finished_at IS NULL)
    ),

    INDEX idx_bja_history (
        job_id, started_at
    )

) ENGINE=InnoDB;

-- TABLE: customer_devices
-- Purpose: Customer devices records and associated relationships.
CREATE TABLE customer_devices (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    customer_id BIGINT UNSIGNED NOT NULL,
    device_id BIGINT UNSIGNED NOT NULL,

    linked_by_user_id BIGINT UNSIGNED NOT NULL,
    linked_at DATETIME(6) NOT NULL,

    unlinked_by_user_id BIGINT UNSIGNED NULL,
    unlinked_at DATETIME(6) NULL,
    unlink_reason VARCHAR(1000) NULL,

    active_device_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN unlinked_at IS NULL
                THEN device_id ELSE NULL END
        ) STORED,

    UNIQUE KEY uq_cd_active_device (
        active_device_id
    ),

    UNIQUE KEY uq_cd_identity (
        id, customer_id, device_id
    ),

    FOREIGN KEY (customer_id)
        REFERENCES customers(id),

    FOREIGN KEY (device_id)
        REFERENCES device_references(id),

    FOREIGN KEY (linked_by_user_id)
        REFERENCES users(id),

    FOREIGN KEY (unlinked_by_user_id)
        REFERENCES users(id),

    CHECK (
        (unlinked_at IS NULL
         AND unlinked_by_user_id IS NULL
         AND unlink_reason IS NULL)
        OR
        (unlinked_at IS NOT NULL
         AND unlinked_at >= linked_at
         AND unlinked_by_user_id IS NOT NULL
         AND unlink_reason IS NOT NULL
         AND CHAR_LENGTH(TRIM(unlink_reason)) > 0)
    ),

    INDEX idx_cd_customer (
        customer_id, unlinked_at, device_id
    ),

    INDEX idx_cd_device_history (
        device_id, linked_at
    )
) ENGINE=InnoDB;

ALTER TABLE auctions
    ADD COLUMN customer_id BIGINT UNSIGNED NULL,
    ADD COLUMN customer_device_id BIGINT UNSIGNED NULL,

    ADD UNIQUE KEY uq_auction_customer (
        id, customer_id
    ),

    ADD CONSTRAINT fk_auction_customer_device
        FOREIGN KEY (
            customer_device_id,
            customer_id,
            device_reference_id
        )
        REFERENCES customer_devices (
            id, customer_id, device_id
        ),

    ADD CONSTRAINT chk_auction_customer_identity
        CHECK (
            (customer_id IS NULL
             AND customer_device_id IS NULL)
            OR
            (customer_id IS NOT NULL
             AND customer_device_id IS NOT NULL)
        );

-- TABLE: task_evidence_snapshot_service_proofs
-- Purpose: Task evidence snapshot service proofs records and associated relationships.
CREATE TABLE task_evidence_snapshot_service_proofs (
    snapshot_id BIGINT UNSIGNED NOT NULL,
    task_id BIGINT UNSIGNED NOT NULL,
    proof_id BIGINT UNSIGNED NOT NULL,

    PRIMARY KEY (snapshot_id, proof_id),

    FOREIGN KEY (snapshot_id, task_id)
        REFERENCES task_evidence_snapshots (
            id, task_id
        ),

    FOREIGN KEY (proof_id, task_id)
        REFERENCES service_task_proofs (
            id, task_id
        )
) ENGINE=InnoDB;

ALTER TABLE task_approvals
    ADD UNIQUE KEY uq_tap_decision_identity (
        id, task_id, snapshot_id,
        approval_stage, decision
    );

ALTER TABLE task_approvals
    ADD COLUMN required_vendor_stage
        ENUM('VENDOR','ADMIN') NULL,

    ADD COLUMN required_vendor_decision
        ENUM('APPROVED','REJECTED') NULL,

    ADD CONSTRAINT chk_tap_vendor_decision
        CHECK (
            (approval_stage = 'VENDOR'
             AND required_vendor_stage IS NULL
             AND required_vendor_decision IS NULL)
            OR
            (approval_stage = 'ADMIN'
             AND required_vendor_stage IS NOT NULL
             AND required_vendor_stage = 'VENDOR'
             AND required_vendor_decision IS NOT NULL
             AND required_vendor_decision = 'APPROVED')
        ),

    ADD CONSTRAINT fk_tap_approved_vendor
        FOREIGN KEY (
            vendor_approval_id,
            task_id,
            snapshot_id,
            required_vendor_stage,
            required_vendor_decision
        )
        REFERENCES task_approvals (
            id, task_id, snapshot_id,
            approval_stage, decision
        );

ALTER TABLE invoices
    ADD COLUMN required_approval_stage
        ENUM('VENDOR','ADMIN')
        NOT NULL DEFAULT 'ADMIN',

    ADD COLUMN required_approval_decision
        ENUM('APPROVED','REJECTED')
        NOT NULL DEFAULT 'APPROVED',

    ADD CONSTRAINT chk_invoice_final_approval
        CHECK (
            required_approval_stage = 'ADMIN'
            AND required_approval_decision = 'APPROVED'
        ),

    ADD CONSTRAINT fk_invoice_final_approval
        FOREIGN KEY (
            final_approval_id,
            task_id,
            snapshot_id,
            required_approval_stage,
            required_approval_decision
        )
        REFERENCES task_approvals (
            id, task_id, snapshot_id,
            approval_stage, decision
        );

ALTER TABLE payments
    ADD UNIQUE KEY uq_payment_customer_currency (
        id, customer_id, currency
    );

ALTER TABLE invoices
    ADD UNIQUE KEY uq_invoice_customer_currency (
        id, customer_id, currency
    );

ALTER TABLE payment_allocations
    ADD COLUMN customer_id BIGINT UNSIGNED NOT NULL,

    ADD CONSTRAINT fk_pa_payment_customer
        FOREIGN KEY (
            payment_id, customer_id, currency
        )
        REFERENCES payments (
            id, customer_id, currency
        ),

    ADD CONSTRAINT fk_pa_invoice_customer
        FOREIGN KEY (
            invoice_id, customer_id, currency
        )
        REFERENCES invoices (
            id, customer_id, currency
        ),

    ADD UNIQUE KEY uq_pa_reversal_identity (
        id, payment_id, invoice_id, currency
    );

ALTER TABLE payment_refunds
    ADD UNIQUE KEY uq_refund_payment_currency (
        id, payment_id, currency
    );

-- TABLE: payment_allocation_reversals
-- Purpose: Payment allocation reversals records and associated relationships.
CREATE TABLE payment_allocation_reversals (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    allocation_id BIGINT UNSIGNED NOT NULL,
    payment_id BIGINT UNSIGNED NOT NULL,
    invoice_id BIGINT UNSIGNED NOT NULL,
    refund_id BIGINT UNSIGNED NULL,

    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    reversal_type ENUM(
        'REFUND','PAYMENT_REVERSAL',
        'ALLOCATION_CORRECTION'
    ) NOT NULL,

    amount DECIMAL(20,4) NOT NULL,
    reason VARCHAR(1000) NOT NULL,

    actor_user_id BIGINT UNSIGNED NOT NULL,

    request_id VARCHAR(128)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    request_fingerprint BINARY(32) NOT NULL,
    created_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_par_request (
        actor_user_id, request_id
    ),

    FOREIGN KEY (
        allocation_id, payment_id,
        invoice_id, currency
    )
    REFERENCES payment_allocations (
        id, payment_id, invoice_id, currency
    ),

    FOREIGN KEY (refund_id, payment_id, currency)
        REFERENCES payment_refunds (
            id, payment_id, currency
        ),

    FOREIGN KEY (actor_user_id)
        REFERENCES users(id),

    CHECK (amount > 0),
    CHECK (CHAR_LENGTH(TRIM(reason)) > 0),
    CHECK (CHAR_LENGTH(request_id) > 0),

    CHECK (
        (reversal_type = 'REFUND'
         AND refund_id IS NOT NULL)
        OR
        (reversal_type <> 'REFUND'
         AND refund_id IS NULL)
    )
) ENGINE=InnoDB;

ALTER TABLE vendor_payout_attempts
    ADD COLUMN successful_payout_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status = 'SUCCEEDED'
                THEN payout_id ELSE NULL END
        ) STORED,

    ADD UNIQUE KEY uq_payout_single_success (
        successful_payout_id
    );

ALTER TABLE task_notification_outbox
    MODIFY COLUMN event_type ENUM(
        'DRIVER_REASSIGNMENT_OFFER',
        'DRIVER_INITIAL_OFFER',
        'DRIVER_CONTINUATION_OFFER'
    ) NOT NULL;

ALTER TABLE task_notification_outbox
    DROP CHECK chk_notification_generation,

    ADD CONSTRAINT chk_notification_generation_v2
        CHECK (
            (event_type = 'DRIVER_INITIAL_OFFER'
             AND offer_generation = 0)
            OR
            (event_type IN (
                'DRIVER_REASSIGNMENT_OFFER',
                'DRIVER_CONTINUATION_OFFER'
             )
             AND offer_generation > 0)
        );

ALTER TABLE task_offer_generations
    ADD UNIQUE KEY uq_generation_purpose (
        task_id, offer_generation, generation_type
    );

ALTER TABLE task_notification_outbox
    ADD COLUMN generation_type ENUM(
        'INITIAL','CONTINUATION','REASSIGNMENT'
    ) NULL,

    ADD CONSTRAINT fk_outbox_generation_purpose
        FOREIGN KEY (
            task_id, offer_generation, generation_type
        )
        REFERENCES task_offer_generations (
            task_id, offer_generation, generation_type
        ),

    ADD CONSTRAINT chk_outbox_event_purpose
        CHECK (
            generation_type IS NULL
            OR
            (generation_type = 'INITIAL'
             AND event_type = 'DRIVER_INITIAL_OFFER')
            OR
            (generation_type = 'CONTINUATION'
             AND event_type = 'DRIVER_CONTINUATION_OFFER')
            OR
            (generation_type = 'REASSIGNMENT'
             AND event_type = 'DRIVER_REASSIGNMENT_OFFER')
        );

-- TABLE: service_task_photos
-- Purpose: Service task photos records and associated relationships.
CREATE TABLE service_task_photos (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    proof_id BIGINT UNSIGNED NOT NULL,
    photo_number INT UNSIGNED NOT NULL,

    evidence_category ENUM(
        'BEFORE','AFTER','ADDITIONAL'
    ) NOT NULL,

    storage_key VARCHAR(255)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    content_sha256 BINARY(32) NOT NULL,
    file_size_bytes BIGINT UNSIGNED NOT NULL,

    content_type ENUM(
        'image/jpeg','image/png','image/webp'
    ) NOT NULL,

    captured_at DATETIME(6) NULL,
    stored_at DATETIME(6) NOT NULL,
    verified_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_stp_photo (
        proof_id, photo_number
    ),

    UNIQUE KEY uq_stp_storage (
        storage_key
    ),

    FOREIGN KEY (proof_id)
        REFERENCES service_task_proofs(id),

    CHECK (photo_number > 0),
    CHECK (file_size_bytes > 0),
    CHECK (CHAR_LENGTH(TRIM(storage_key)) > 0),
    CHECK (verified_at >= stored_at),

    CHECK (
        captured_at IS NULL
        OR captured_at <= stored_at
    )
) ENGINE=InnoDB;

-- TABLE: notification_delivery_attempts
-- Purpose: Notification delivery attempts records and associated relationships.
CREATE TABLE notification_delivery_attempts (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    delivery_id BIGINT UNSIGNED NOT NULL,
    attempt_number INT UNSIGNED NOT NULL,

    attempt_status ENUM(
        'RUNNING',
        'SUCCEEDED',
        'FAILED',
        'OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'RUNNING',

    provider_code VARCHAR(64) NOT NULL,

    provider_reference VARCHAR(191)
        CHARACTER SET ascii COLLATE ascii_bin NULL,

    started_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NULL,

    error_code VARCHAR(100) NULL,
    response_digest BINARY(32) NULL,

    unresolved_delivery_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status IN (
                'RUNNING','OUTCOME_UNKNOWN'
            )
            THEN delivery_id ELSE NULL END
        ) STORED,

    successful_delivery_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status = 'SUCCEEDED'
            THEN delivery_id ELSE NULL END
        ) STORED,

    UNIQUE KEY uq_nda_attempt (
        delivery_id, attempt_number
    ),

    UNIQUE KEY uq_nda_unresolved (
        unresolved_delivery_id
    ),

    UNIQUE KEY uq_nda_success (
        successful_delivery_id
    ),

    FOREIGN KEY (delivery_id)
        REFERENCES notification_deliveries(id),

    CHECK (attempt_number > 0),

    CHECK (
        (attempt_status = 'RUNNING'
         AND finished_at IS NULL)
        OR
        (attempt_status <> 'RUNNING'
         AND finished_at IS NOT NULL
         AND finished_at >= started_at)
    ),

    INDEX idx_nda_status (
        attempt_status, started_at
    )
) ENGINE=InnoDB;

ALTER TABLE device_access_grants
    ADD CONSTRAINT fk_dag_device
    FOREIGN KEY (device_id)
    REFERENCES device_references(id);

ALTER TABLE tasks
    ADD UNIQUE KEY uq_task_auction_identity (
        id, auction_id
    );

ALTER TABLE invoices
    ADD COLUMN auction_id BIGINT UNSIGNED NOT NULL,

    ADD CONSTRAINT fk_invoice_task_auction
        FOREIGN KEY (task_id, auction_id)
        REFERENCES tasks(id, auction_id),

    ADD CONSTRAINT fk_invoice_auction_customer
        FOREIGN KEY (auction_id, customer_id)
        REFERENCES auctions(id, customer_id);

ALTER TABLE auctions
    ADD UNIQUE KEY uq_auction_type_identity (
        id, auction_type
    );

ALTER TABLE tasks
    ADD CONSTRAINT fk_task_auction_type
        FOREIGN KEY (auction_id, task_type)
        REFERENCES auctions(id, auction_type),

    ADD UNIQUE KEY uq_task_type_identity (
        id, task_type
    );

ALTER TABLE gas_filling_contracts
    ADD COLUMN task_type
        ENUM('GAS_FILLING','SERVICE')
        NOT NULL DEFAULT 'GAS_FILLING',

    ADD CONSTRAINT chk_gfc_task_type
        CHECK (task_type = 'GAS_FILLING'),

    ADD CONSTRAINT fk_gfc_task_type
        FOREIGN KEY (task_id, task_type)
        REFERENCES tasks(id, task_type);

ALTER TABLE service_task_details
    ADD COLUMN task_type
        ENUM('GAS_FILLING','SERVICE')
        NOT NULL DEFAULT 'SERVICE',

    ADD CONSTRAINT chk_std_task_type
        CHECK (task_type = 'SERVICE'),

    ADD CONSTRAINT fk_std_task_type
        FOREIGN KEY (task_id, task_type)
        REFERENCES tasks(id, task_type);

ALTER TABLE invoices
    ADD COLUMN task_type
        ENUM('GAS_FILLING','SERVICE') NOT NULL,

    ADD CONSTRAINT fk_invoice_task_type
        FOREIGN KEY (task_id, task_type)
        REFERENCES tasks(id, task_type),

    ADD CONSTRAINT chk_invoice_task_type
        CHECK (
            (invoice_type = 'GAS'
             AND task_type = 'GAS_FILLING')
            OR
            (invoice_type = 'SERVICE'
             AND task_type = 'SERVICE')
        );

ALTER TABLE auction_awards
    ADD UNIQUE KEY uq_award_contract_identity (
        id, auction_id,
        winning_vendor_id, winning_bid_id
    );

-- TABLE: auction_contract_snapshots
-- Purpose: Auction contract snapshots records and associated relationships.
CREATE TABLE auction_contract_snapshots (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    award_id BIGINT UNSIGNED NOT NULL,
    auction_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,
    winning_bid_id BIGINT UNSIGNED NOT NULL,

    task_type ENUM(
        'GAS_FILLING','SERVICE'
    ) NOT NULL,

    completion_basis ENUM(
        'TARGET_PERCENTAGE',
        'CONTRACTED_QUANTITY',
        'SERVICE_SCOPE'
    ) NOT NULL,

    target_percentage DECIMAL(7,4) NULL,
    contracted_quantity_kg DECIMAL(18,6) NULL,

    currency CHAR(3)
        CHARACTER SET ascii
        COLLATE ascii_bin NOT NULL,

    agreed_bid_amount DECIMAL(20,4) NOT NULL,

    pricing_terms JSON NOT NULL,
    scope_terms JSON NOT NULL,

    contract_sha256 BINARY(32) NOT NULL,

    frozen_by_user_id BIGINT UNSIGNED NOT NULL,
    frozen_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_acs_award (award_id),

    UNIQUE KEY uq_acs_identity (
        id, award_id, auction_id,
        vendor_id, task_type
    ),

    FOREIGN KEY (
        award_id, auction_id,
        vendor_id, winning_bid_id
    )
    REFERENCES auction_awards (
        id, auction_id,
        winning_vendor_id, winning_bid_id
    ),

    FOREIGN KEY (auction_id, task_type)
        REFERENCES auctions(id, auction_type),

    FOREIGN KEY (frozen_by_user_id)
        REFERENCES users(id),

    CHECK (agreed_bid_amount >= 0),

    CHECK (
        (
            task_type = 'GAS_FILLING'
            AND completion_basis = 'TARGET_PERCENTAGE'
            AND target_percentage IS NOT NULL
            AND target_percentage > 0
            AND target_percentage <= 100
            AND contracted_quantity_kg IS NULL
        )
        OR
        (
            task_type = 'GAS_FILLING'
            AND completion_basis = 'CONTRACTED_QUANTITY'
            AND contracted_quantity_kg IS NOT NULL
            AND contracted_quantity_kg > 0
            AND target_percentage IS NULL
        )
        OR
        (
            task_type = 'SERVICE'
            AND completion_basis = 'SERVICE_SCOPE'
            AND target_percentage IS NULL
            AND contracted_quantity_kg IS NULL
        )
    )
) ENGINE=InnoDB;

ALTER TABLE tasks
    ADD COLUMN contract_snapshot_id
        BIGINT UNSIGNED NOT NULL,

    ADD CONSTRAINT fk_task_frozen_contract
        FOREIGN KEY (
            contract_snapshot_id,
            award_id,
            auction_id,
            vendor_id,
            task_type
        )
        REFERENCES auction_contract_snapshots (
            id, award_id, auction_id,
            vendor_id, task_type
        );

ALTER TABLE tasks
    ADD UNIQUE KEY uq_task_contract_vendor (
        id, contract_snapshot_id, vendor_id
    );

ALTER TABLE auction_contract_snapshots
    ADD UNIQUE KEY uq_acs_vendor_currency (
        id, vendor_id, currency
    );

-- TABLE: vendor_payables
-- Purpose: Amounts payable to vendors.
CREATE TABLE vendor_payables (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_id BIGINT UNSIGNED NOT NULL,
    contract_snapshot_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,

    final_approval_id BIGINT UNSIGNED NOT NULL,
    snapshot_id BIGINT UNSIGNED NOT NULL,

    required_approval_stage
        ENUM('VENDOR','ADMIN')
        NOT NULL DEFAULT 'ADMIN',

    required_approval_decision
        ENUM('APPROVED','REJECTED')
        NOT NULL DEFAULT 'APPROVED',

    currency CHAR(3)
        CHARACTER SET ascii
        COLLATE ascii_bin NOT NULL,

    gross_amount DECIMAL(20,4) NOT NULL,

    commission_amount DECIMAL(20,4)
        NOT NULL DEFAULT 0,

    calculation_details JSON NOT NULL,
    calculation_sha256 BINARY(32) NOT NULL,

    created_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_payable_task (task_id),

    UNIQUE KEY uq_payable_approval (
        final_approval_id
    ),

    UNIQUE KEY uq_payable_vendor_currency (
        id, vendor_id, currency
    ),

    FOREIGN KEY (
        task_id,
        contract_snapshot_id,
        vendor_id
    )
    REFERENCES tasks (
        id,
        contract_snapshot_id,
        vendor_id
    ),

    FOREIGN KEY (
        contract_snapshot_id,
        vendor_id,
        currency
    )
    REFERENCES auction_contract_snapshots (
        id,
        vendor_id,
        currency
    ),

    FOREIGN KEY (
        final_approval_id,
        task_id,
        snapshot_id,
        required_approval_stage,
        required_approval_decision
    )
    REFERENCES task_approvals (
        id,
        task_id,
        snapshot_id,
        approval_stage,
        decision
    ),

    CONSTRAINT chk_vpay_admin
        CHECK (
            required_approval_stage = 'ADMIN'
            AND required_approval_decision = 'APPROVED'
        ),

    CONSTRAINT chk_vpay_amount
        CHECK (gross_amount >= 0),

    CONSTRAINT chk_vpay_commission
        CHECK (commission_amount = 0),

    INDEX idx_vpay_vendor (
        vendor_id, created_at
    )
) ENGINE=InnoDB;

ALTER TABLE vendor_payables
    ADD UNIQUE KEY uq_vpay_amount_identity (
        id, vendor_id, currency, gross_amount
    );

-- TABLE: vendor_payout_items
-- Purpose: Vendor payout items records and associated relationships.
CREATE TABLE vendor_payout_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    payout_id BIGINT UNSIGNED NOT NULL,
    payable_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,

    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    gross_amount DECIMAL(20,4) NOT NULL,
    commission_amount DECIMAL(20,4) NOT NULL DEFAULT 0,
    deduction_amount DECIMAL(20,4) NOT NULL DEFAULT 0,
    net_amount DECIMAL(20,4) NOT NULL,

    deduction_details JSON NULL,

    created_at DATETIME(6) NOT NULL,
    released_at DATETIME(6) NULL,

    release_reason VARCHAR(1000) NULL,
    released_by_user_id BIGINT UNSIGNED NULL,

    active_payable_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN released_at IS NULL
                THEN payable_id ELSE NULL END
        ) STORED,

    UNIQUE KEY uq_vpi_active_payable (
        active_payable_id
    ),

    UNIQUE KEY uq_vpi_payout_payable (
        payout_id, payable_id
    ),

    UNIQUE KEY uq_vpi_payable_identity (
        id, payout_id, payable_id,
        vendor_id, currency
    ),

    FOREIGN KEY (payout_id, vendor_id, currency)
        REFERENCES vendor_payouts(
            id, vendor_id, currency
        ),

    FOREIGN KEY (
        payable_id, vendor_id, currency, gross_amount
    )
        REFERENCES vendor_payables(
            id, vendor_id, currency, gross_amount
        ),

    FOREIGN KEY (released_by_user_id)
        REFERENCES users(id),

    CHECK (gross_amount > 0),
    CHECK (commission_amount = 0),
    CHECK (deduction_amount >= 0),
    CHECK (deduction_amount <= gross_amount),
    CHECK (net_amount = gross_amount - deduction_amount),

    CHECK (
        deduction_amount = 0
        OR deduction_details IS NOT NULL
    ),

    CHECK (
        (
            released_at IS NULL
            AND release_reason IS NULL
            AND released_by_user_id IS NULL
        )
        OR
        (
            released_at IS NOT NULL
            AND released_at >= created_at
            AND release_reason IS NOT NULL
            AND CHAR_LENGTH(TRIM(release_reason)) > 0
            AND released_by_user_id IS NOT NULL
        )
    )
) ENGINE=InnoDB;

ALTER TABLE vendor_payout_attempts
    ADD COLUMN protected_payout_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status IN (
                'PREPARED',
                'SUBMITTED',
                'OUTCOME_UNKNOWN',
                'SUCCEEDED'
            )
            THEN payout_id ELSE NULL END
        ) STORED,

    ADD UNIQUE KEY uq_payout_protected_attempt (
        protected_payout_id
    ),

    ADD UNIQUE KEY uq_vpa_settlement_status (
        id, payout_id, attempt_status
    );

ALTER TABLE vendor_payout_items
    ADD UNIQUE KEY uq_vpi_settlement_amounts (
        id, payout_id, payable_id,
        vendor_id, currency,
        gross_amount, deduction_amount, net_amount
    );

-- TABLE: vendor_payout_settlements
-- Purpose: Vendor payout settlements records and associated relationships.
CREATE TABLE vendor_payout_settlements (
    payable_id BIGINT UNSIGNED PRIMARY KEY,

    payout_id BIGINT UNSIGNED NOT NULL,
    payout_item_id BIGINT UNSIGNED NOT NULL,
    payout_attempt_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,

    currency CHAR(3)
        CHARACTER SET ascii COLLATE ascii_bin NOT NULL,

    required_attempt_status ENUM(
        'PREPARED','SUBMITTED','SUCCEEDED',
        'FAILED','OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'SUCCEEDED',

    gross_amount DECIMAL(20,4) NOT NULL,
    commission_amount DECIMAL(20,4) NOT NULL DEFAULT 0,
    deduction_amount DECIMAL(20,4) NOT NULL,
    net_amount DECIMAL(20,4) NOT NULL,

    reconciliation_sha256 BINARY(32) NOT NULL,

    settled_at DATETIME(6) NOT NULL,

    UNIQUE KEY uq_vps_item (
        payout_item_id
    ),

    FOREIGN KEY (
        payout_item_id, payout_id, payable_id,
        vendor_id, currency,
        gross_amount, deduction_amount, net_amount
    )
    REFERENCES vendor_payout_items (
        id, payout_id, payable_id,
        vendor_id, currency,
        gross_amount, deduction_amount, net_amount
    ),

    FOREIGN KEY (
        payout_attempt_id,
        payout_id,
        required_attempt_status
    )
    REFERENCES vendor_payout_attempts (
        id, payout_id, attempt_status
    ),

    CHECK (required_attempt_status = 'SUCCEEDED'),
    CHECK (gross_amount > 0),
    CHECK (commission_amount = 0),
    CHECK (deduction_amount >= 0),
    CHECK (deduction_amount <= gross_amount),
    CHECK (net_amount = gross_amount - deduction_amount),

    INDEX idx_vps_vendor (
        vendor_id, settled_at
    )
) ENGINE=InnoDB;

-- TABLE: payment_refund_attempts
-- Purpose: Payment refund attempts records and associated relationships.
CREATE TABLE payment_refund_attempts (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    refund_id BIGINT UNSIGNED NOT NULL,
    attempt_number INT UNSIGNED NOT NULL,

    provider_code VARCHAR(64) NOT NULL,

    idempotency_key VARCHAR(128)
        CHARACTER SET ascii
        COLLATE ascii_bin NOT NULL,

    external_reference VARCHAR(191)
        CHARACTER SET ascii
        COLLATE ascii_bin NULL,

    request_sha256 BINARY(32) NOT NULL,
    reconciliation_sha256 BINARY(32) NULL,

    attempt_status ENUM(
        'PREPARED',
        'SUBMITTED',
        'SUCCEEDED',
        'FAILED',
        'OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'PREPARED',

    created_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NULL,

    protected_refund_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status IN (
                'PREPARED',
                'SUBMITTED',
                'OUTCOME_UNKNOWN',
                'SUCCEEDED'
            )
            THEN refund_id ELSE NULL END
        ) STORED,

    UNIQUE KEY uq_pra_protected (
        protected_refund_id
    ),

    UNIQUE KEY uq_pra_number (
        refund_id, attempt_number
    ),

    UNIQUE KEY uq_pra_provider_request (
        provider_code, idempotency_key
    ),

    UNIQUE KEY uq_pra_provider_reference (
        provider_code, external_reference
    ),

    UNIQUE KEY uq_pra_status_identity (
        id, refund_id, attempt_status
    ),

    FOREIGN KEY (refund_id)
        REFERENCES payment_refunds(id),

    CHECK (attempt_number > 0),

    CHECK (
        CHAR_LENGTH(TRIM(provider_code)) > 0
    ),

    CHECK (
        CHAR_LENGTH(idempotency_key) > 0
    ),

    CHECK (
        (
            attempt_status IN ('SUCCEEDED','FAILED')
            AND finished_at IS NOT NULL
            AND finished_at >= created_at
            AND reconciliation_sha256 IS NOT NULL
        )
        OR
        (
            attempt_status NOT IN ('SUCCEEDED','FAILED')
            AND finished_at IS NULL
        )
    ),

    INDEX idx_pra_status (
        attempt_status, created_at
    )
) ENGINE=InnoDB;

ALTER TABLE payment_refunds
    ADD INDEX idx_refund_reservation (
        payment_id, refund_status, amount
    );

ALTER TABLE notification_endpoints
    ALTER COLUMN endpoint_status
        SET DEFAULT 'DISABLED',

    ADD CONSTRAINT chk_ne_verified_active
        CHECK (
            endpoint_status <> 'ACTIVE'
            OR verified_at IS NOT NULL
        );

ALTER TABLE notification_deliveries
    ADD COLUMN fencing_version
        BIGINT UNSIGNED NOT NULL DEFAULT 0,

    ADD CONSTRAINT chk_nd_processing_fence
        CHECK (
            delivery_status <> 'PROCESSING'
            OR fencing_version > 0
        );

ALTER TABLE notification_delivery_attempts
    ADD COLUMN fencing_version
        BIGINT UNSIGNED NOT NULL,

    ADD COLUMN provider_request_key VARCHAR(128)
        CHARACTER SET ascii
        COLLATE ascii_bin NOT NULL,

    ADD COLUMN request_sha256 BINARY(32) NOT NULL,

    ADD COLUMN protected_delivery_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status IN (
                'RUNNING',
                'OUTCOME_UNKNOWN',
                'SUCCEEDED'
            )
            THEN delivery_id ELSE NULL END
        ) STORED,

    ADD UNIQUE KEY uq_nda_protected (
        protected_delivery_id
    ),

    ADD UNIQUE KEY uq_nda_fence (
        delivery_id, fencing_version
    ),

    ADD UNIQUE KEY uq_nda_provider_request (
        provider_code, provider_request_key
    ),

    ADD CONSTRAINT chk_nda_fence
        CHECK (fencing_version > 0),

    ADD CONSTRAINT chk_nda_request_key
        CHECK (
            CHAR_LENGTH(provider_request_key) > 0
        );

ALTER TABLE background_job_attempts
    ADD COLUMN protected_job_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN attempt_status IN (
                'RUNNING',
                'OUTCOME_UNKNOWN',
                'SUCCEEDED'
            )
            THEN job_id ELSE NULL END
        ) STORED,

    ADD UNIQUE KEY uq_bja_protected (
        protected_job_id
    );

ALTER TABLE task_approvals
    ADD COLUMN successful_final_task_id
        BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN approval_stage = 'ADMIN'
                 AND decision = 'APPROVED'
                THEN task_id
                ELSE NULL
            END
        ) STORED,

    ADD UNIQUE KEY uq_tap_single_final_success (
        successful_final_task_id
    );

ALTER TABLE payment_refunds
    ADD COLUMN successful_attempt_id
        BIGINT UNSIGNED NULL,

    ADD COLUMN required_attempt_status ENUM(
        'PREPARED',
        'SUBMITTED',
        'SUCCEEDED',
        'FAILED',
        'OUTCOME_UNKNOWN'
    ) NULL,

    ADD CONSTRAINT fk_refund_successful_attempt
        FOREIGN KEY (
            successful_attempt_id,
            id,
            required_attempt_status
        )
        REFERENCES payment_refund_attempts (
            id,
            refund_id,
            attempt_status
        ),

    ADD CONSTRAINT chk_refund_successful_attempt
        CHECK (
            (
                refund_status = 'COMPLETED'
                AND successful_attempt_id IS NOT NULL
                AND required_attempt_status IS NOT NULL
                AND required_attempt_status = 'SUCCEEDED'
            )
            OR
            (
                refund_status <> 'COMPLETED'
                AND successful_attempt_id IS NULL
                AND required_attempt_status IS NULL
            )
        );



-- SOURCE: 01-recovery-challenges.sql

-- TABLE: auth_recovery_challenges
-- Purpose: Auth recovery challenges records and associated relationships.
CREATE TABLE auth_recovery_challenges (
    challenge_id CHAR(48)
        CHARACTER SET ascii COLLATE ascii_bin
        NOT NULL PRIMARY KEY,

    user_id BIGINT UNSIGNED NOT NULL,
    endpoint_id BIGINT UNSIGNED NOT NULL,

    channel ENUM('EMAIL','SMS') NOT NULL,
    endpoint_digest BINARY(32) NOT NULL,
    endpoint_updated_at DATETIME(6) NOT NULL,

    authorization_revision BIGINT UNSIGNED NOT NULL,

    otp_digest BINARY(32) NOT NULL,
    digest_key_version INT UNSIGNED NOT NULL,

    issued_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NOT NULL,

    attempt_count TINYINT UNSIGNED NOT NULL DEFAULT 0,

    status ENUM(
        'ACTIVE','CONSUMED','EXPIRED',
        'LOCKED','REVOKED','SUPERSEDED'
    ) NOT NULL DEFAULT 'ACTIVE',

    closed_at DATETIME(6) NULL,

    active_user_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN status='ACTIVE'
                 THEN user_id ELSE NULL END
        ) STORED,

    UNIQUE KEY uq_arc_active_user (
        active_user_id
    ),

    UNIQUE KEY uq_arc_identity (
        challenge_id,user_id
    ),

    FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT,

    FOREIGN KEY (endpoint_id,user_id)
        REFERENCES notification_endpoints(id,user_id)
        ON DELETE RESTRICT,

    CHECK (authorization_revision >= 1),
    CHECK (digest_key_version >= 1),
    CHECK (attempt_count <= 5),

    CHECK (
        expires_at = DATE_ADD(
            issued_at, INTERVAL 5 MINUTE
        )
    ),

    CHECK (
        (status='ACTIVE' AND closed_at IS NULL
         AND attempt_count < 5)
        OR
        (status<>'ACTIVE' AND closed_at IS NOT NULL
         AND closed_at >= issued_at)
    ),

    CHECK (
        status <> 'LOCKED'
        OR attempt_count = 5
    ),

    CHECK (
        status <> 'CONSUMED'
        OR (
            closed_at < expires_at
            AND attempt_count < 5
        )
    ),

    INDEX idx_arc_user_history (
        user_id,issued_at
    ),

    INDEX idx_arc_expiry (
        status,expires_at
    )
) ENGINE=InnoDB;



-- SOURCE: 02-recovery-grants.sql
-- Single-use password reset authorization.

-- TABLE: auth_recovery_grants
-- Purpose: Auth recovery grants records and associated relationships.
CREATE TABLE auth_recovery_grants (
    grant_id CHAR(48)
        CHARACTER SET ascii COLLATE ascii_bin
        NOT NULL PRIMARY KEY,

    challenge_id CHAR(48)
        CHARACTER SET ascii COLLATE ascii_bin
        NOT NULL,

    user_id BIGINT UNSIGNED NOT NULL,

    grant_digest BINARY(32) NOT NULL,
    digest_key_version INT UNSIGNED NOT NULL,

    authorization_revision BIGINT UNSIGNED NOT NULL,

    issued_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NOT NULL,

    status ENUM(
        'ACTIVE','CONSUMED','EXPIRED','REVOKED'
    ) NOT NULL DEFAULT 'ACTIVE',

    closed_at DATETIME(6) NULL,

    active_user_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE WHEN status='ACTIVE'
                 THEN user_id ELSE NULL END
        ) STORED,

    UNIQUE KEY uq_arg_challenge (
        challenge_id
    ),

    UNIQUE KEY uq_arg_digest (
        grant_digest
    ),

    UNIQUE KEY uq_arg_active_user (
        active_user_id
    ),

    FOREIGN KEY (challenge_id,user_id)
        REFERENCES auth_recovery_challenges(
            challenge_id,user_id
        )
        ON DELETE RESTRICT,

    CHECK (authorization_revision >= 1),
    CHECK (digest_key_version >= 1),

    CHECK (
        expires_at = DATE_ADD(
            issued_at, INTERVAL 5 MINUTE
        )
    ),

    CHECK (
        (status='ACTIVE' AND closed_at IS NULL)
        OR
        (status<>'ACTIVE' AND closed_at IS NOT NULL
         AND closed_at >= issued_at)
    ),

    CHECK (
        status <> 'CONSUMED'
        OR closed_at < expires_at
    ),

    INDEX idx_arg_user_history (
        user_id,issued_at
    ),

    INDEX idx_arg_expiry (
        status,expires_at
    )
) ENGINE=InnoDB;



-- SOURCE: 03-recovery-rate-limits.sql
-- Persistent recovery throttling.
-- Store keyed subject digests, not raw IP addresses.

-- TABLE: auth_recovery_rate_limits
-- Purpose: Auth recovery rate limits records and associated relationships.
CREATE TABLE auth_recovery_rate_limits (
    scope ENUM(
        'ACCOUNT_REQUEST',
        'IDENTIFIER_REQUEST',
        'IP_REQUEST',
        'ACCOUNT_VERIFY',
        'IP_VERIFY',
        'ACCOUNT_RESET',
        'IP_RESET'
    ) NOT NULL,

    subject_digest BINARY(32) NOT NULL,

    window_started_at DATETIME(6) NOT NULL,
    window_expires_at DATETIME(6) NOT NULL,

    request_count INT UNSIGNED NOT NULL DEFAULT 0,

    blocked_until DATETIME(6) NULL,
    last_request_at DATETIME(6) NOT NULL,

    PRIMARY KEY (scope,subject_digest),

    CHECK (
        window_expires_at > window_started_at
    ),

    CHECK (
        last_request_at >= window_started_at
    ),

    INDEX idx_arrl_expiry (
        window_expires_at
    )
) ENGINE=InnoDB;



-- SOURCE: 04-recovery-outbox.sql
-- Dedicated password recovery notification outbox.
-- Never store plaintext OTP or provider credentials.

-- TABLE: auth_recovery_outbox
-- Purpose: Auth recovery outbox records and associated relationships.
CREATE TABLE auth_recovery_outbox (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    challenge_id CHAR(48)
        CHARACTER SET ascii COLLATE ascii_bin
        NOT NULL,

    recipient_user_id BIGINT UNSIGNED NOT NULL,

    channel ENUM('EMAIL','SMS') NOT NULL,

    encrypted_payload VARBINARY(2048) NULL,
    payload_nonce BINARY(12) NULL,
    encryption_key_version INT UNSIGNED NOT NULL,

    idempotency_key CHAR(64)
        CHARACTER SET ascii COLLATE ascii_bin
        NOT NULL,

    status ENUM(
        'PENDING','PROCESSING','DELIVERED',
        'SUPPRESSED','DEAD_LETTER','OUTCOME_UNKNOWN'
    ) NOT NULL DEFAULT 'PENDING',

    attempt_count INT UNSIGNED NOT NULL DEFAULT 0,
    max_attempts INT UNSIGNED NOT NULL DEFAULT 3,

    fencing_version BIGINT UNSIGNED NOT NULL DEFAULT 0,

    lease_token BINARY(32) NULL,
    lease_expires_at DATETIME(6) NULL,

    created_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NOT NULL,
    next_attempt_at DATETIME(6) NULL,

    closed_at DATETIME(6) NULL,
    last_error_code VARCHAR(64) NULL,

    UNIQUE KEY uq_aro_challenge (
        challenge_id
    ),

    UNIQUE KEY uq_aro_idempotency (
        idempotency_key
    ),

    UNIQUE KEY uq_aro_nonce (
        encryption_key_version,payload_nonce
    ),

    FOREIGN KEY (challenge_id,recipient_user_id)
        REFERENCES auth_recovery_challenges(
            challenge_id,user_id
        )
        ON DELETE RESTRICT,

    CHECK (encryption_key_version >= 1),
    CHECK (max_attempts BETWEEN 1 AND 3),
    CHECK (attempt_count <= max_attempts),
    CHECK (expires_at > created_at),

    CHECK (
        next_attempt_at IS NULL
        OR (
            next_attempt_at >= created_at
            AND next_attempt_at < expires_at
        )
    ),

    CHECK (
        (status='PENDING'
         AND next_attempt_at IS NOT NULL)
        OR
        (status<>'PENDING'
         AND next_attempt_at IS NULL)
    ),

    CHECK (
        (status='PROCESSING'
         AND lease_token IS NOT NULL
         AND lease_expires_at IS NOT NULL
         AND lease_expires_at <= expires_at
         AND fencing_version > 0
         AND attempt_count > 0)
        OR
        (status<>'PROCESSING'
         AND lease_token IS NULL
         AND lease_expires_at IS NULL)
    ),

    CHECK (
        (status IN ('PENDING','PROCESSING')
         AND encrypted_payload IS NOT NULL
         AND payload_nonce IS NOT NULL)
        OR
        (status NOT IN ('PENDING','PROCESSING')
         AND encrypted_payload IS NULL
         AND payload_nonce IS NULL)
    ),

    CHECK (
        (status IN (
            'DELIVERED','SUPPRESSED','DEAD_LETTER'
         )
         AND closed_at IS NOT NULL
         AND closed_at >= created_at)
        OR
        (status NOT IN (
            'DELIVERED','SUPPRESSED','DEAD_LETTER'
         )
         AND closed_at IS NULL)
    ),

    INDEX idx_aro_dispatch (
        status,next_attempt_at,id
    ),

    INDEX idx_aro_lease (
        status,lease_expires_at
    )
) ENGINE=InnoDB;

-- AUTHENTICATION V3: external-identity.sql
-- GETMAN identity mapping.
-- NOT AUTHORIZED FOR EXECUTION.
-- No Datalogger schema modifications.

-- TABLE: auth_external_identities
-- Purpose: External identity mappings for GETMAN authentication; DATA_LOGGER remains separate.
CREATE TABLE auth_external_identities (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    user_id BIGINT UNSIGNED NOT NULL,

    identity_source ENUM('DATA_LOGGER') NOT NULL,

    external_user_id BIGINT UNSIGNED NOT NULL,

    external_role ENUM('ADMIN','SUBADMIN') NOT NULL,

    status ENUM('ACTIVE','DISABLED')
        NOT NULL DEFAULT 'DISABLED',

    created_at DATETIME(6)
        NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    updated_at DATETIME(6)
        NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (id),

    UNIQUE KEY uq_external_identity (
        identity_source,
        external_user_id
    ),

    UNIQUE KEY uq_external_local_user (
        user_id
    ),

    CONSTRAINT fk_external_identity_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT,

    CONSTRAINT ck_external_user_id
        CHECK (external_user_id > 0)

) ENGINE=InnoDB;

-- AUTHENTICATION V3: user-locks.sql
-- GETMAN ONLY
-- Requires users.id BIGINT UNSIGNED.
-- Requires InnoDB.
-- No Datalogger modifications.

-- TABLE: auth_user_locks
-- Purpose: User authentication lock records.
CREATE TABLE auth_user_locks (
    user_id BIGINT UNSIGNED NOT NULL,

    PRIMARY KEY (user_id),

    CONSTRAINT fk_auth_user_lock_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT

) ENGINE=InnoDB;

-- AUTHENTICATION V3: session-binding-v3.sql
-- GETMAN ONLY
-- MYSQL BOOLEAN CONSTRAINT CORRECTION V3

ALTER TABLE auth_sessions
    ADD COLUMN identity_source
        ENUM('LOCAL','DATA_LOGGER') NULL,
    ADD COLUMN external_user_id
        BIGINT UNSIGNED NULL,
    ADD COLUMN external_role
        ENUM('ADMIN','SUBADMIN') NULL,
    ADD CONSTRAINT chk_session_identity_source
        CHECK (
            (
                identity_source IS NULL
                AND external_user_id IS NULL
                AND external_role IS NULL
            )
            OR
            (
                identity_source IS NOT NULL
                AND identity_source = 'LOCAL'
                AND external_user_id IS NULL
                AND external_role IS NULL
            )
            OR
            (
                identity_source IS NOT NULL
                AND identity_source = 'DATA_LOGGER'
                AND external_user_id IS NOT NULL
                AND external_user_id > 0
                AND external_role IS NOT NULL
                AND external_role IN ('ADMIN','SUBADMIN')
            )
        );


-- Administrative security additions (fresh install only).
INSERT INTO roles (code, description) VALUES
 ('SUPER_ADMIN','Designated DATA_LOGGER Administrator; full operational access and protected Admin deletion'),
 ('ADMIN','Full operational access; cannot delete privileged accounts'),
 ('SUBADMIN','Explicitly assigned permissions'),
 ('VENDOR','Vendor operations'), ('DRIVER','Driver operations'),
 ('TECHNICIAN','Service operations'), ('CUSTOMER','Customer operations');

-- Logical deletion preserves all historical foreign keys and account identity.
ALTER TABLE users
 ADD COLUMN deleted_at DATETIME(6) NULL,
 ADD COLUMN deleted_by_user_id BIGINT UNSIGNED NULL,
 ADD COLUMN deletion_reason VARCHAR(500) NULL,
 ADD CONSTRAINT fk_users_deleted_by FOREIGN KEY (deleted_by_user_id) REFERENCES users(id),
 ADD CONSTRAINT chk_users_deletion_metadata CHECK (
   (deleted_at IS NULL AND deleted_by_user_id IS NULL AND deletion_reason IS NULL)
   OR (deleted_at IS NOT NULL AND deleted_by_user_id IS NOT NULL
       AND deletion_reason IS NOT NULL AND status = 'DISABLED'));

-- Independent two-person payout approval, including Super Admin.
ALTER TABLE vendor_payouts ADD CONSTRAINT chk_payout_distinct_approver
 CHECK (approved_by_user_id IS NULL OR approved_by_user_id <> created_by_user_id);

DELIMITER $$
-- No physical account deletion: use controlled logical deletion.
CREATE DEFINER=`getman_schema_owner`@`localhost` TRIGGER trg_users_no_physical_delete BEFORE DELETE ON users
FOR EACH ROW BEGIN
 SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Physical account deletion prohibited';
END$$

-- Deleted identities cannot be silently reactivated or rewritten.
CREATE DEFINER=`getman_schema_owner`@`localhost` TRIGGER trg_users_deleted_immutable BEFORE UPDATE ON users
FOR EACH ROW BEGIN
 IF OLD.deleted_at IS NOT NULL AND (
   NOT (NEW.deleted_at <=> OLD.deleted_at) OR
   NOT (NEW.deleted_by_user_id <=> OLD.deleted_by_user_id) OR
   NOT (NEW.deletion_reason <=> OLD.deletion_reason) OR NEW.status <> 'DISABLED') THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Deleted account cannot be reactivated';
 END IF;
END$$

-- Keep external identity reservations, including disabled links.
CREATE DEFINER=`getman_schema_owner`@`localhost` TRIGGER trg_external_identity_no_delete BEFORE DELETE ON auth_external_identities
FOR EACH ROW BEGIN
 SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'External identity history must be retained';
END$$
CREATE DEFINER=`getman_schema_owner`@`localhost` TRIGGER trg_external_identity_guard BEFORE UPDATE ON auth_external_identities
FOR EACH ROW BEGIN
 IF NEW.user_id <> OLD.user_id OR NEW.external_user_id <> OLD.external_user_id
    OR NEW.identity_source <> OLD.identity_source THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'External identity binding is immutable';
 END IF;
 IF NEW.external_user_id=1 AND NEW.external_role <> 'ADMIN' THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Designated external Administrator role required';
 END IF;
 IF NEW.status = 'ACTIVE' AND EXISTS (SELECT 1 FROM users WHERE id = NEW.user_id AND deleted_at IS NOT NULL) THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Deleted account cannot be linked again';
 END IF;
END$$

-- Reject new external links to logically deleted users.
CREATE DEFINER=`getman_schema_owner`@`localhost` TRIGGER trg_external_identity_insert_guard BEFORE INSERT ON auth_external_identities
FOR EACH ROW BEGIN
 IF EXISTS (SELECT 1 FROM users WHERE id=NEW.user_id AND deleted_at IS NOT NULL) THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Deleted account cannot be linked again';
 END IF;
 IF NEW.external_user_id=1 AND NEW.external_role <> 'ADMIN' THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Designated external Administrator role required';
 END IF;
END$$

-- Controlled deletion: actor ID MUST come from a verified server-side session.
-- Call outside an existing transaction. Restrict EXECUTE to trusted backend.
-- Direct privileged-table writes must be restricted separately; this procedure
-- cannot authenticate an application user merely from a supplied numeric ID.
CREATE DEFINER=`getman_schema_owner`@`localhost` PROCEDURE getman_delete_admin(IN p_actor BIGINT UNSIGNED,
 IN p_target BIGINT UNSIGNED, IN p_reason VARCHAR(500))
SQL SECURITY DEFINER
BEGIN
 DECLARE v_actor BIGINT UNSIGNED DEFAULT NULL;
 DECLARE v_target BIGINT UNSIGNED DEFAULT NULL;
 DECLARE v_now DATETIME(6);
 DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
 START TRANSACTION;
 IF p_actor IS NULL OR p_target IS NULL OR p_actor = p_target OR p_reason IS NULL OR CHAR_LENGTH(TRIM(p_reason)) = 0 THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Invalid deletion request';
 END IF;
 SELECT id INTO v_actor FROM users WHERE id=p_actor AND status='ACTIVE' AND deleted_at IS NULL FOR UPDATE;
 SELECT id INTO v_target FROM users WHERE id=p_target AND deleted_at IS NULL FOR UPDATE;
 IF v_actor IS NULL OR v_target IS NULL OR NOT EXISTS (
   SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
   JOIN auth_external_identities e ON e.user_id=ur.user_id
   WHERE ur.user_id=p_actor AND r.code='SUPER_ADMIN' AND e.identity_source='DATA_LOGGER'
     AND e.external_user_id=1 AND e.external_role='ADMIN' AND e.status='ACTIVE') THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Designated Super Admin required';
 END IF;
 IF NOT EXISTS (SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=p_target AND r.code='ADMIN')
 OR EXISTS (SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=p_target AND r.code='SUPER_ADMIN')
 OR EXISTS (SELECT 1 FROM auth_external_identities WHERE user_id=p_target AND external_user_id=1) THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Target is not a deletable Admin';
 END IF;
 SET v_now=CURRENT_TIMESTAMP(6);
 UPDATE users SET status='DISABLED',deleted_at=v_now,deleted_by_user_id=p_actor,deletion_reason=TRIM(p_reason) WHERE id=p_target;
 UPDATE auth_external_identities SET status='DISABLED' WHERE user_id=p_target;
 UPDATE auth_sessions SET revoked_at=GREATEST(v_now,issued_at) WHERE user_id=p_target AND revoked_at IS NULL;
 UPDATE auth_refresh_tokens t JOIN auth_sessions s ON s.session_id=t.session_id SET t.revoked_at=GREATEST(v_now,t.issued_at) WHERE s.user_id=p_target AND t.revoked_at IS NULL;
 UPDATE auth_recovery_challenges SET status='REVOKED',closed_at=GREATEST(v_now,issued_at)
 WHERE user_id=p_target AND status='ACTIVE';
 UPDATE auth_recovery_grants SET status='REVOKED',closed_at=GREATEST(v_now,issued_at)
 WHERE user_id=p_target AND status='ACTIVE';
 UPDATE auth_recovery_outbox SET status='SUPPRESSED',closed_at=GREATEST(v_now,created_at),
 encrypted_payload=NULL,payload_nonce=NULL,next_attempt_at=NULL,lease_token=NULL,lease_expires_at=NULL
 WHERE recipient_user_id=p_target AND status='PENDING';
 -- In-flight delivery cannot be recalled; workers must revalidate authorization.
 INSERT INTO auth_user_revisions(user_id,authorization_revision) VALUES(p_target,2)
 ON DUPLICATE KEY UPDATE authorization_revision=authorization_revision+1;
 INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id,event_details)
 VALUES(p_actor,'ADMIN_DELETED','USER',p_target,JSON_OBJECT('reason',TRIM(p_reason)));
 COMMIT;
END$$
DELIMITER ;

-- Deployment gates: verify external identity non-reuse, privileged role assignment,
-- trusted actor/session checks, restricted grants, recovery revocation tests,
-- onboarding policy, clean install, migration, concurrency and rollback tests.
-- Other previously identified schema/performance gaps are not resolved here.
