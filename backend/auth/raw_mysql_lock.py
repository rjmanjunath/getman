"""Offline raw MySQL transaction lock adapter."""

from backend.auth.auth_user_lock import (
    AuthenticationLockError,
    normalize_user_ids
)

LOCK_SQL = (
    "SELECT user_id FROM auth_user_locks "
    "WHERE user_id=%s FOR UPDATE"
)


def acquire_raw_user_locks(conn, user_ids):

    ordered = normalize_user_ids(user_ids)

    if conn.in_transaction is not True:
        raise AuthenticationLockError(
            "Active transaction required"
        )

    cursor = conn.cursor(dictionary=True)

    try:
        for uid in ordered:

            cursor.execute(LOCK_SQL, (uid,))

            row = cursor.fetchone()

            if not isinstance(row, dict):
                raise AuthenticationLockError(
                    "Authentication lock unavailable"
                )

            locked = row.get("user_id")

            if type(locked) is not int or locked != uid:
                raise AuthenticationLockError(
                    "Authentication lock unavailable"
                )

    finally:
        cursor.close()

    return ordered


def acquire_raw_user_lock(conn, user_id):

    acquire_raw_user_locks(conn, (user_id,))

    return user_id
