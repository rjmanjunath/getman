-- GETMAN V1
-- Migration 001a: Foundation hardening
-- DRAFT ONLY - DO NOT EXECUTE
-- Requires Migration 001.
-- MySQL 8.0 / InnoDB.

-- Prevent duplicate active Subadmin permission grants.
-- Historical revoked grants remain available.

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

-- Prevent a worker having multiple active vendor memberships.
-- Historical memberships remain available.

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

-- Record vendor approval, suspension, blacklist and restoration.
-- Authorization is enforced by the application service.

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

-- Preserve worker approval and suspension decisions.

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

-- Record every permission grant and revocation.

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
