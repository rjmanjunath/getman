"""Trusted role-specific authorization for business monitoring."""

from dataclasses import dataclass

from .trusted_account_guard_v2 import ACCOUNT_ACTOR_ROLES

from .runtime_account_service_v2 import (
    require_trusted_account_actor,
    load_locked_account_session,
    now_utc,
)


@dataclass(frozen=True)
class MonitoringActor:

    user_id: int
    role: str
    account_status: str
    vendor_id: int | None = None


def build_monitoring_authorizer(source_authorizer):

    if not callable(source_authorizer):
        raise TypeError("Trusted source authorizer required")

    def authorize_monitoring_actor(conn, principal):

        if principal.role not in ACCOUNT_ACTOR_ROLES:
            raise PermissionError(
                "Monitoring authorization denied"
            )

        if conn.in_transaction is not True:
            raise PermissionError(
                "Authorization transaction required"
            )

        with conn.cursor() as cursor:

            state, binding = load_locked_account_session(
                cursor,
                principal,
            )

        require_trusted_account_actor(
            principal,
            state,
            True,
            now_utc(),
        )

        allowed = source_authorizer(
            conn,
            state,
            binding,
        )

        uid = require_trusted_account_actor(
            principal,
            state,
            allowed,
            now_utc(),
        )

        vendor_id = None

        if principal.role == "VENDOR":

            if state.identity_source != "LOCAL":
                raise PermissionError(
                    "Vendor authorization denied"
                )

            with conn.cursor() as cursor:

                cursor.execute(
                    "SELECT id,status FROM vendors "
                    "WHERE owner_user_id=%s "
                    "ORDER BY id FOR UPDATE",
                    (uid,),
                )

                rows = cursor.fetchall()

            if (
                len(rows) != 1
                or rows[0][1] != "APPROVED"
                or type(rows[0][0]) is not int
                or not 1 <= rows[0][0] < 2**64
            ):
                raise PermissionError(
                    "Vendor ownership denied"
                )

            vendor_id = rows[0][0]

        if conn.in_transaction is not True:
            raise PermissionError(
                "Authorization transaction lost"
            )

        return MonitoringActor(
            user_id=uid,
            role=principal.role,
            account_status=state.account_status,
            vendor_id=vendor_id,
        )

    return authorize_monitoring_actor
