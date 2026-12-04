from datetime import datetime, timezone
from types import SimpleNamespace

from .account_transaction import execute_atomic
from .locked_session_loader import load_locked_session

from .transaction_token_authority import (
    bind_verified_transaction_claims,
    require_unexpired_token,
)

from .trusted_super_admin_guard import (
    require_trusted_super_admin,
)

def execute_authorized_read(
    connection_factory,
    verified_claims,
    source_authorizer,
    operation,
):
    authority = bind_verified_transaction_claims(
        verified_claims
    )

    def authorize(conn):
        principal = require_unexpired_token(authority)

        with conn.cursor() as cursor:
            state, binding = load_locked_session(
                cursor, principal
            )

        require_trusted_super_admin(
            principal,
            state,
            True,
            datetime.now(timezone.utc),
        )

        allowed = source_authorizer(
            conn, state, binding
        )

        require_unexpired_token(authority)

        uid = require_trusted_super_admin(
            principal,
            state,
            allowed,
            datetime.now(timezone.utc),
        )

        return SimpleNamespace(
            user_id=uid,
            role="SUPER_ADMIN",
            account_status="ACTIVE",
        )

    def read_operation(cursor, actor):
        require_unexpired_token(authority)

        result = operation(cursor, actor)

        require_unexpired_token(authority)

        return result

    return execute_atomic(
        connection_factory,
        authorize,
        read_operation,
    )
