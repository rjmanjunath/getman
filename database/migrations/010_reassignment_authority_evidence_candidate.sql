-- GETMAN OFFLINE MIGRATION CANDIDATE
-- NOT AUTHORIZED FOR EXECUTION
-- Production deployment: HOLD
-- Prerequisites: reviewed migrations 001 through 009.
--
-- Evidence must be inserted in the same transaction
-- as the original reassignment authorization.
-- No retrospective reconstruction from current roles.
-- No UPDATE or DELETE permitted for evidence writers.
-- Historical records survive session revocation.
-- All timestamps use UTC.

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
