-- GETMAN ONLY
-- Read-only verification candidate.

SELECT COUNT(*) AS missing_user_locks
FROM users u
LEFT JOIN auth_user_locks l
    ON l.user_id = u.id
WHERE l.user_id IS NULL;

SELECT COUNT(*) AS orphan_user_locks
FROM auth_user_locks l
LEFT JOIN users u
    ON u.id = l.user_id
WHERE u.id IS NULL;
