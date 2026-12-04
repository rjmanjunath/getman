"""Authentication locking using an existing transaction."""

from backend.auth.auth_user_lock import (
    AuthenticationLockError,
    normalize_user_ids,
)

LOCK_SQL = (
    "SELECT user_id FROM auth_user_locks "
    "WHERE user_id=%s FOR UPDATE"
)


def acquire_transaction_user_locks(tx, user_ids):

    ordered = normalize_user_ids(user_ids)

    tx.require_active()

    cursor = tx.cursor

    for uid in ordered:

        cursor.execute(LOCK_SQL, (uid,))

        rows = cursor.fetchall()

        if len(rows) != 1:
            raise AuthenticationLockError(
                "Authentication lock unavailable"
            )

        row = rows[0]

        if not isinstance(row, dict):
            raise AuthenticationLockError(
                "Invalid authentication lock"
            )

        locked = row.get("user_id")

        if type(locked) is not int or locked != uid:
            raise AuthenticationLockError(
                "Authentication lock mismatch"
            )

    return ordered


def acquire_transaction_user_lock(tx, user_id):

    acquire_transaction_user_locks(tx, (user_id,))

    return user_id
