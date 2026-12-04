-- GETMAN V1
-- Migration 001: Identity, permissions, vendors and workers
-- Target: MySQL 8.0
-- DRAFT ONLY - NOT AUTHORIZED FOR EXECUTION
-- Apply only to a separately approved isolated database.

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

CREATE TABLE roles (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(50) NOT NULL UNIQUE,
    description VARCHAR(255)
) ENGINE=InnoDB;

CREATE TABLE user_roles (
    user_id BIGINT UNSIGNED NOT NULL,
    role_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (user_id, role_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (role_id) REFERENCES roles(id)
) ENGINE=InnoDB;

CREATE TABLE permissions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(255)
) ENGINE=InnoDB;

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
