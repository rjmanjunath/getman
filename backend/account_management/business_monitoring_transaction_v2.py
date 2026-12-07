"""Internal transaction executor for protected business reads.

Not an HTTP endpoint.
Authorization must be supplied by a trusted runtime adapter.
"""

from .account_transaction import execute_atomic
from .trusted_account_guard_v2 import ACCOUNT_ACTOR_ROLES

from .runtime_account_service_v2 import (
    bind_account_transaction_claims,
    require_unexpired_token,
)


def execute_business_monitoring(
    *,
    connection_factory,
    verified_claims,
    required_role,
    authorize_actor,
    operation,
):

    if required_role not in ACCOUNT_ACTOR_ROLES:
        raise ValueError("Unsupported monitoring role")

    if not callable(connection_factory):
        raise TypeError("Connection factory required")

    if not callable(authorize_actor):
        raise TypeError("Authorization adapter required")

    if not callable(operation):
        raise TypeError("Monitoring operation required")

    authority = bind_account_transaction_claims(
        verified_claims
    )

    def authorize(conn):

        principal = require_unexpired_token(authority)

        if principal.role != required_role:
            raise PermissionError(
                "Monitoring authorization denied"
            )

        actor = authorize_actor(conn, principal)

        if (
            actor is None
            or actor.role != required_role
            or actor.user_id != principal.user_id
            or actor.account_status != "ACTIVE"
        ):
            raise PermissionError(
                "Monitoring authorization denied"
            )

        require_unexpired_token(authority)

        return actor

    def protected_read(cursor, actor):

        require_unexpired_token(authority)

        result = operation(cursor, actor)

        require_unexpired_token(authority)

        return result

    return execute_atomic(
        connection_factory,
        authorize,
        protected_read,
    )
