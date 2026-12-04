-- GETMAN ONLY
-- MYSQL BOOLEAN CONSTRAINT CORRECTION V3
-- ISOLATED REHEARSAL ONLY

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
