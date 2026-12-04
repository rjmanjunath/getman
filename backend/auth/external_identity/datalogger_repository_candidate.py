"""Restricted Datalogger authentication repository."""

from .datalogger_auth_candidate import verify_identity


IDENTITY_SQL = '\nSELECT\n    user_id,\n    user_name,\n    role,\n    password,\n    approved\nFROM getman_auth_private.v_external_auth_identity\nWHERE user_name = %s\nLIMIT 2\n'


class DataloggerUnavailable(RuntimeError):
    pass


class DataloggerAuthRepository:

    def __init__(self, connection_factory):
        if not callable(connection_factory):
            raise TypeError("Connection factory required")

        self.connection_factory = connection_factory

    def authenticate(
        self,
        username,
        password,
        *,
        eligibility_check
    ):
        if not isinstance(username, str):
            return None

        if not isinstance(password, str):
            return None

        if not 1 <= len(username) <= 100:
            return None

        if not 1 <= len(password.encode("utf-8")) <= 180:
            return None

        conn = None
        cursor = None
        rows = []
        result = None
        failed = False

        try:
            conn = self.connection_factory()
            cursor = conn.cursor()

            cursor.execute(
                "START TRANSACTION READ ONLY"
            )

            cursor.execute(
                "SELECT DATABASE(), CURRENT_USER()"
            )

            identity = cursor.fetchone()

            if identity != {
                "DATABASE()": 'getman_auth_private',
                "CURRENT_USER()":
                    "getman_datalogger@127.0.0.1"
            }:
                raise DataloggerUnavailable(
                    "Unexpected database identity"
                )

            cursor.execute(
                IDENTITY_SQL,
                (username,)
            )

            rows = cursor.fetchall()

            result = verify_identity(
                rows,
                username,
                password,
                eligibility_check=eligibility_check
            )

        except Exception:
            failed = True

        finally:
            for row in rows:
                if isinstance(row, dict):
                    row.pop("password", None)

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
                "Authentication service unavailable"
            )

        return result
