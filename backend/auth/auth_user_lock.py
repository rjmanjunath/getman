"""GETMAN offline transaction lock candidate."""

from sqlalchemy import text


class AuthenticationLockError(RuntimeError):
    pass


MAX_USER_ID = (1 << 64) - 1


LOCK_SQL = text("""
    SELECT user_id
    FROM auth_user_locks
    WHERE user_id = :uid
    FOR UPDATE
""")


def normalize_user_ids(user_ids):

    values = tuple(user_ids)

    if not values:
        raise AuthenticationLockError(
            "User identity required"
        )

    for uid in values:
        if type(uid) is not int:
            raise AuthenticationLockError(
                "Invalid user identity"
            )

        if not 1 <= uid <= MAX_USER_ID:
            raise AuthenticationLockError(
                "Invalid user identity"
            )

    return tuple(sorted(set(values)))


def acquire_user_locks(db, user_ids):

    ordered = normalize_user_ids(user_ids)

    if not db.in_transaction():
        raise AuthenticationLockError(
            "Active transaction required"
        )

    for uid in ordered:

        locked = db.execute(
            LOCK_SQL,
            {"uid": uid}
        ).scalar_one_or_none()

        if type(locked) is not int or locked != uid:
            raise AuthenticationLockError(
                "Authentication lock unavailable"
            )

    return ordered


def acquire_user_lock(db, user_id):

    acquire_user_locks(db, (user_id,))

    return user_id
