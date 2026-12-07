"""Secure synthetic DATA_LOGGER authentication."""

import secrets
from functools import lru_cache

from backend.database_local import require_local_environment

from backend.auth.passwords_candidate import (
    hash_password,
    verify_password,
)

from .local_connection import (
    open_local_external_connection,
)

from .datalogger_auth_candidate import (
    DataloggerIdentity,
    mapped_role,
)

from .legacy_approval_candidate import (
    legacy_approval_compatible,
)

from .datalogger_repository_candidate import (
    DataloggerUnavailable,
)


ALLOWED_IDENTITIES = {
    1001: ("demo_admin", "ADMIN"),
    1002: ("demo_subadmin", "SUBADMIN"),
}


@lru_cache(maxsize=1)
def dummy_hash():
    return hash_password(secrets.token_urlsafe(32))


def parse_identity(row):

    uid = row.get("user_id")

    if type(uid) is not int:
        return None

    expected = ALLOWED_IDENTITIES.get(uid)

    if expected is None:
        return None

    username = row.get("user_name")

    role = mapped_role(
        row.get("role"),
        uid,
        username,
    )

    if (username, role) != expected:
        return None

    if row.get("enabled") != 1:
        return None

    identity = DataloggerIdentity(
        source="data_logger",
        user_id=uid,
        username=username,
        role=role,
        approved=row.get("approved"),
    )

    if not legacy_approval_compatible(identity):
        return None

    return identity


class LocalExternalRepository:

    def authenticate(
        self,
        username,
        password,
        *,
        eligibility_check,
    ):
        require_local_environment()

        if type(username) is not str:
            return None

        if type(password) is not str:
            return None

        if not callable(eligibility_check):
            return None

        try:
            size = len(password.encode("utf-8"))
            username.encode("utf-8")
        except UnicodeError:
            return None

        if not 1 <= size <= 72:
            return None

        if not 1 <= len(username) <= 45:
            return None

        conn = open_local_external_connection()

        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT
                        u.user_id,
                        u.user_name,
                        u.role,
                        u.approved,
                        c.password_hash,
                        c.enabled
                    FROM data_logger.user_details u
                    JOIN getman_local_auth.credentials c
                        ON c.external_user_id=u.user_id
                    WHERE u.user_name=%s
                    AND u.user_id IN (1001,1002)
                    LIMIT 2
                """, (username,))

                rows = cur.fetchall()

        except Exception:
            raise DataloggerUnavailable(
                "Local authentication unavailable"
            ) from None

        finally:
            try:
                conn.rollback()
            finally:
                conn.close()

        row = rows[0] if len(rows) == 1 else None

        encoded = (
            row["password_hash"]
            if row is not None
            else dummy_hash()
        )

        valid = verify_password(password, encoded)

        if not valid or row is None:
            return None

        identity = parse_identity(row)

        if identity is None:
            return None

        if identity.username != username:
            return None

        if eligibility_check(identity) is not True:
            return None

        return identity

    def lookup(self, external_user_id):
        require_local_environment()

        if type(external_user_id) is not int:
            return None

        if external_user_id not in ALLOWED_IDENTITIES:
            return None

        conn = open_local_external_connection()

        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT
                        u.user_id,
                        u.user_name,
                        u.role,
                        u.approved,
                        c.enabled
                    FROM data_logger.user_details u
                    JOIN getman_local_auth.credentials c
                        ON c.external_user_id=u.user_id
                    WHERE u.user_id=%s
                    LIMIT 2
                """, (external_user_id,))

                rows = cur.fetchall()

                if len(rows) != 1:
                    return None

                return parse_identity(rows[0])

        except Exception:
            raise DataloggerUnavailable(
                "Local identity unavailable"
            ) from None

        finally:
            try:
                conn.rollback()
            finally:
                conn.close()
