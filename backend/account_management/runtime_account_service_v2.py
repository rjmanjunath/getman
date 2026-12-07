"""Trusted role-aware account creation transaction."""

from datetime import datetime,timezone

from .account_transaction import execute_atomic

from .transaction_authority_v2 import (
    bind_account_transaction_claims,
)

from .transaction_token_authority import (
    require_unexpired_token,
)

from .trusted_account_guard_v2 import (
    require_trusted_account_actor,
)

from .locked_account_session_v2 import (
    load_locked_account_session,
)

from .account_creation_plan_v2 import (
    prepare_account_creation,
)

from .account_storage_v2 import (
    store_planned_account,
)

from .profile_cursor_insert_v2 import (
    insert_common_profile,
)

from .profile_dispatch_v2 import (
    write_role_profile,
)


def now_utc():

    return datetime.now(timezone.utc)


def create_authorized_account_v2(
    connection_factory,
    verified_claims,
    target_role,
    validated_data,
    password_hash,
    source_authorizer,
):

    if not callable(source_authorizer):
        raise TypeError("Trusted source authorizer required")

    authority = bind_account_transaction_claims(
        verified_claims
    )

    principal = authority.principal

    require_unexpired_token(authority)

    data = dict(validated_data)

    def authorize(conn):

        with conn.cursor() as cursor:

            state,binding = load_locked_account_session(
                cursor,principal
            )

        require_trusted_account_actor(
            principal,
            state,
            True,
            now_utc(),
        )

        source_authorized = source_authorizer(
            conn,state,binding
        )

        require_unexpired_token(authority)

        actor_user_id = require_trusted_account_actor(
            principal,
            state,
            source_authorized,
            now_utc(),
        )

        return actor_user_id

    def operation(cursor,actor_user_id):

        require_unexpired_token(authority)

        plan = prepare_account_creation(
            cursor,
            actor_user_id=actor_user_id,
            actor_role=principal.role,
            actor_status="ACTIVE",
            target_role=target_role,
            validated_data=data,
        )

        result = store_planned_account(
            cursor,
            creator_role=principal.role,
            plan=plan,
            data=data,
            password_hash=password_hash,
            common_profile_writer=insert_common_profile,
            role_profile_writer=write_role_profile,
        )

        require_unexpired_token(authority)

        build_account_response(result)
        return result

    return execute_atomic(
        connection_factory,
        authorize,
        operation,
    )

from .account_response_v2 import build_account_response
