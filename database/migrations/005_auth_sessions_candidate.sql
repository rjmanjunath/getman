-- GETMAN V1
-- Migration 005: Authentication sessions and refresh tokens
-- TARGET: MySQL 8.0
--
-- DRAFT ONLY - NOT AUTHORIZED FOR EXECUTION.
-- Requires migration 001.
-- No production database access authorized.
--
-- All timestamps are UTC.
-- Application must use atomic transactions for refresh rotation.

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


-- ROLLOUT REQUIREMENTS:
--
-- 1. Provision authorization revision records for existing users.
-- 2. Verify user/session identity relationships.
-- 3. Persist refresh-token hashes only.
-- 4. Insert replacement token and consume previous token
--    in the same transaction.
-- 5. On replay, revoke session and all associated refresh tokens.
-- 6. Increment authorization revision transactionally.
-- 7. Preserve historical session and token records.
--
-- EXECUTION: NOT AUTHORIZED.
