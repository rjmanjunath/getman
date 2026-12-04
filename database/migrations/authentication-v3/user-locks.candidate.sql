-- GETMAN ONLY
-- OFFLINE MIGRATION CANDIDATE
-- NOT AUTHORIZED FOR EXECUTION
-- Requires users.id BIGINT UNSIGNED.
-- Requires InnoDB.
-- No Datalogger modifications.

CREATE TABLE auth_user_locks (
    user_id BIGINT UNSIGNED NOT NULL,

    PRIMARY KEY (user_id),

    CONSTRAINT fk_auth_user_lock_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT

) ENGINE=InnoDB;
