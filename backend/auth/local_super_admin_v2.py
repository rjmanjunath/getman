"""Database-backed LOCAL Super Admin authorization."""

from sqlalchemy import text

from backend.config import get_settings

from backend.database_local import (
    LOCAL_IDENTITY,
    require_local_environment,
)

MAX_ID = (1 << 64) - 1

REHEARSAL_IDENTITY = (
    "getman_local45_atomic",
    "getman_local45_writer@localhost",
    "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
)


def valid_id(value):
    return type(value) is int and 1 <= value <= MAX_ID


def trusted_database(db):

    if get_settings().app_env != "development":
        return False

    require_local_environment()

    identity = tuple(
        db.execute(text(
            "SELECT DATABASE(), CURRENT_USER(), @@server_uuid"
        )).one()
    )

    return identity in (
        tuple(LOCAL_IDENTITY),
        REHEARSAL_IDENTITY,
        (
            "getman_local45_atomic",
            "getman_local46_lifecycle@localhost",
            "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
        ),
        (
            "getman_local45_atomic",
            "getman_local46_auth@localhost",
            "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
        ),
    )


def authorize_local_super_admin_v2(db, uid, revision):

    if not valid_id(uid):
        return False

    if not valid_id(revision):
        return False

    try:

        if not trusted_database(db):
            return False

        count = db.execute(text("""
            SELECT COUNT(*)
            FROM users u

            JOIN auth_user_revisions rev
                ON rev.user_id=u.id

            JOIN auth_user_locks l
                ON l.user_id=u.id

            WHERE u.id=:uid

              AND u.status='ACTIVE'

              AND u.deleted_at IS NULL

              AND rev.authorization_revision=:revision

              AND (
                  SELECT COUNT(*)
                  FROM user_roles ur
                  WHERE ur.user_id=u.id
              )=1

              AND EXISTS (
                  SELECT 1
                  FROM user_roles ur
                  JOIN roles r ON r.id=ur.role_id
                  WHERE ur.user_id=u.id
                  AND r.code='SUPER_ADMIN'
              )

              AND NOT EXISTS (
                  SELECT 1
                  FROM auth_external_identities e
                  WHERE e.user_id=u.id
              )

        """), {
            "uid": uid,
            "revision": revision,
        }).scalar_one()

        return type(count) is int and count == 1

    except Exception:
        return False
