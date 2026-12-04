"""GETMAN offline user-lock initialization candidate."""

from sqlalchemy import text

from backend.auth.auth_user_lock import (
    AuthenticationLockError,
    normalize_user_ids,
)


def initialize_user_lock(db, user_id):

    uid = normalize_user_ids(
        (user_id,)
    )[0]

    if not db.in_transaction():
        raise AuthenticationLockError(
            "Active transaction required"
        )

    result = db.execute(
        text("""
            INSERT INTO auth_user_locks
                (user_id)
            VALUES (:uid)
        """),
        {"uid": uid},
    )

    if result.rowcount != 1:
        raise AuthenticationLockError(
            "User lock initialization failed"
        )

    return uid
