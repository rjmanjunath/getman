"""Authenticated transactional account approval service.

Internal service. Requires verified authentication claims
and a trusted database connection factory.
"""

from .lifecycle_ordered_authority_v2 import (
    build_ordered_lifecycle_authorizer,
)

from .account_approval_policy_v2 import (
    APPROVAL_TARGETS,
    valid_id,
)

from .approval_authority_v2 import (
    build_approval_authority,
    require_unexpired_token,
)

from .approval_operation_v2 import (
    execute_approval_operation,
)

from .approval_transaction_v2 import execute_connection_atomic

from .account_response_v2 import reference_identifier


def approve_authorized_account_v2(
    *,
    connection_factory,
    verified_claims,
    target_user_id,
    target_role,
    source_authorizer,
):

    if not callable(connection_factory):
        raise TypeError("Connection factory required")

    if not callable(source_authorizer):
        raise TypeError("Trusted source authorizer required")

    if not valid_id(target_user_id):
        raise ValueError("Invalid target account")

    if (
        type(target_role) is not str
        or target_role not in APPROVAL_TARGETS
    ):
        raise ValueError("Unsupported approval target")

    authority, authorize = build_approval_authority(
        verified_claims,
        source_authorizer,
    )

    principal = authority.principal

    def operation(conn, actor_user_id):

        require_unexpired_token(authority)

        result = execute_approval_operation(
            conn,
            actor_user_id=actor_user_id,
            actor_role=principal.role,
            target_user_id=target_user_id,
            target_role=target_role,
        )

        if type(result) is not dict:
            raise RuntimeError("Invalid approval response")

        if set(result) != {
            "user_id",
            "role",
            "status",
            "public_id",
        }:
            raise RuntimeError("Unexpected approval response")

        if result["user_id"] != str(target_user_id):
            raise RuntimeError("Approval target mismatch")

        if result["role"] != target_role:
            raise RuntimeError("Approval role mismatch")

        if result["status"] != "ACTIVE":
            raise RuntimeError("Invalid approval status")

        reference_identifier(
            result["public_id"],
            target_role,
        )

        require_unexpired_token(authority)

        return result

    ordered_authorize = build_ordered_lifecycle_authorizer(
        authorize=authorize,
        actor_user_id=principal.user_id,
        target_user_id=target_user_id,
        target_role=target_role,
    )

    return execute_connection_atomic(
        connection_factory,
        ordered_authorize,
        operation,
    )
