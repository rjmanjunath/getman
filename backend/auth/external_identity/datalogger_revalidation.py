"""Password-free external identity revalidation."""

from .datalogger_auth_candidate import (
    DataloggerIdentity,
    mapped_role,
)
from .datalogger_repository_candidate import (
    DataloggerUnavailable,
)
from .legacy_approval_candidate import (
    legacy_approval_compatible,
)

MAX_ID = (1 << 64) - 1

REVALIDATION_SQL = '\nSELECT user_id, user_name, role, approved\nFROM getman_auth_private.v_external_revalidation_identity\nWHERE user_id = %s\nLIMIT 2\n'


def valid_id(value):
    return type(value) is int and 1 <= value <= MAX_ID


def parse_identity(rows, expected_id):

    if not valid_id(expected_id):
        return None

    if len(rows) != 1:
        return None

    row = rows[0]

    if not isinstance(row, dict):
        return None

    if set(row) != {
        "user_id", "user_name", "role", "approved"
    }:
        return None

    uid = row["user_id"]

    if not valid_id(uid) or uid != expected_id:
        return None

    username = row["user_name"]

    if not isinstance(username, str):
        return None

    if not 1 <= len(username) <= 100:
        return None

    try:
        username.encode("utf-8")
    except UnicodeError:
        return None

    identity = DataloggerIdentity(
        source='data_logger',
        user_id=uid,
        username=username,
        role=mapped_role(row["role"], uid, username),
        approved=row["approved"],
    )

    if legacy_approval_compatible(identity) is not True:
        return None

    return identity


class DataloggerRevalidationRepository:

    def __init__(self, connection_factory):

        if not callable(connection_factory):
            raise TypeError("Connection factory required")

        self.connection_factory = connection_factory

    def lookup(self, external_user_id):

        if not valid_id(external_user_id):
            return None

        conn = None
        cursor = None
        result = None
        failed = False

        try:
            conn = self.connection_factory()
            cursor = conn.cursor()

            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute("SELECT DATABASE(), CURRENT_USER()")

            if cursor.fetchone() != {
                "DATABASE()": 'getman_auth_private',
                "CURRENT_USER()":
                    "getman_datalogger@127.0.0.1",
            }:
                raise DataloggerUnavailable(
                    "Unexpected database identity"
                )

            cursor.execute(
                REVALIDATION_SQL,
                (external_user_id,),
            )

            result = parse_identity(
                cursor.fetchall(),
                external_user_id,
            )

        except Exception:
            failed = True

        finally:

            if cursor is not None:
                try:
                    cursor.close()
                except Exception:
                    failed = True

            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    failed = True

                try:
                    conn.close()
                except Exception:
                    failed = True

        if failed:
            raise DataloggerUnavailable(
                "Identity revalidation unavailable"
            )

        return result
