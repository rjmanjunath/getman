-- GETMAN ONLY
-- NOT AUTHORIZED FOR EXECUTION
-- Run under controlled migration conditions.
-- Existing and future users require lock rows.

INSERT INTO auth_user_locks (user_id)
SELECT u.id
FROM users u
LEFT JOIN auth_user_locks l
    ON l.user_id = u.id
WHERE l.user_id IS NULL;
