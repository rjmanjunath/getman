"""Trusted role-aware approval transaction authority."""

from datetime import datetime, timezone

from .account_approval_policy_v2 import (
    APPROVER_ROLES,
)

from .transaction_authority_v2 import (
    bind_account_transaction_claims,
)

from .transaction_token_authority import (
    require_unexpired_token,
)

from .locked_account_session_v2 import (
    load_locked_account_session,
)

from .trusted_account_guard_v2 import (
    require_trusted_account_actor,
)


def now_utc():
    return datetime.now(timezone.utc)


def build_approval_authority(
    verified_claims,
    source_authorizer,
):

    if not callable(source_authorizer):
        raise TypeError(
            "Trusted source authorizer required"
        )

    authority = bind_account_transaction_claims(
        verified_claims
    )

    principal = authority.principal

    require_unexpired_token(authority)

    if principal.role not in APPROVER_ROLES:
        raise PermissionError(
            "Approval not authorized"
        )

    def authorize(conn):

        require_unexpired_token(authority)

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

        source_authorized = source_authorizer(
            conn,
            state,
            binding,
        )

        require_unexpired_token(authority)

        actor_user_id = require_trusted_account_actor(
            principal,
            state,
            source_authorized,
            now_utc(),
        )

        if principal.role not in APPROVER_ROLES:
            raise PermissionError(
                "Approval not authorized"
            )

        return actor_user_id

    return authority, authorize
