-- GETMAN identity mapping candidate.
-- NOT AUTHORIZED FOR EXECUTION.
-- No Datalogger schema modifications.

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

