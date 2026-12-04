from datetime import datetime, timezone
from types import SimpleNamespace

from .account_transaction import execute_atomic

from .account_operation import (
    create_account_in_transaction,
)

from .locked_session_loader import load_locked_session

from .transaction_token_authority import (
    bind_verified_transaction_claims,
    require_unexpired_token,
)

from .trusted_super_admin_guard import (
    require_trusted_super_admin,
    TrustedAuthorizationDenied,
)


ALLOWED_ROLES = frozenset({
    "ADMIN",
    "SUBADMIN",
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})


def create_authorized_account(
    connection_factory,
    verified_claims,
    target_role,
    validated_data,
    password_hash,
    source_authorizer,
):
    """
    Internal account creation service candidate.

    All dependencies must originate from trusted
    application code, never from HTTP request fields.

    The source_authorizer must use the same transaction
    and enforce the existing identity-source policy.
    """

    if target_role not in ALLOWED_ROLES:
        raise TrustedAuthorizationDenied(
            "Account role not permitted"
        )

    authority = bind_verified_transaction_claims(
        verified_claims
    )

    def authorize(conn):
        principal = require_unexpired_token(authority)

        with conn.cursor() as cursor:
            state,binding = load_locked_session(
                cursor,principal
            )

        # Check the database state before any external
        # identity revalidation is attempted.
        require_trusted_super_admin(
            principal,state,True,
            datetime.now(timezone.utc),
        )

        source_allowed = source_authorizer(
            conn,state,binding
        )

        require_unexpired_token(authority)

        uid = require_trusted_super_admin(
            principal,
            state,
            source_allowed,
            datetime.now(timezone.utc),
        )

        return SimpleNamespace(
            user_id=uid,
            role="SUPER_ADMIN",
            account_status="ACTIVE",
        )

    def operation(cursor,actor):
        require_unexpired_token(authority)

        result = create_account_in_transaction(
            cursor,
            actor,
            target_role,
            validated_data,
            password_hash,
        )

        require_unexpired_token(authority)

        return result

    return execute_atomic(
        connection_factory,
        authorize,
        operation,
    )
