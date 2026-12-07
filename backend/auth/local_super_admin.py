"""Local development Super Admin authorization."""

from sqlalchemy import text

from backend.config import get_settings
from backend.database_local import (
    LOCAL_IDENTITY,
    require_local_environment,
)


def authorize_development_super_admin(db, uid, revision):

    if get_settings().app_env != "development":
        return False

    try:
        require_local_environment()

        if type(uid) is not int or uid != 1:
            return False

        if type(revision) is not int or revision < 1:
            return False

        identity = db.execute(text(
            "SELECT DATABASE(), CURRENT_USER(), @@server_uuid"
        )).one()

        if tuple(identity) != LOCAL_IDENTITY:
            return False

        row = db.execute(text("""
            SELECT COUNT(*)
            FROM users u
            JOIN auth_user_revisions rev
                ON rev.user_id=u.id
            JOIN auth_user_locks l
                ON l.user_id=u.id
            WHERE u.id=:uid
              AND u.username='superadmin'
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

        return row == 1

    except Exception:
        return False
