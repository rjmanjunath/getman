"""Authenticated transactional account rejection."""

from .lifecycle_ordered_authority_v2 import (
    build_ordered_lifecycle_authorizer,
)

from .account_approval_policy_v2 import (
    APPROVAL_TARGETS,
    valid_id,
)

from .account_rejection_policy_v2 import (
    validate_rejection_reason,
)

from .approval_authority_v2 import (
    build_approval_authority,
    require_unexpired_token,
)

from .approval_transaction_v2 import (
    execute_connection_atomic,
)

from .rejection_operation_v2 import (
    execute_rejection_operation,
)

from .account_response_v2 import reference_identifier


def reject_authorized_account_v2(
    *,
    connection_factory,
    verified_claims,
    target_user_id,
    target_role,
    reason,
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
        raise ValueError("Unsupported rejection target")

    reason = validate_rejection_reason(reason)

    authority,authorize = build_approval_authority(
        verified_claims,
        source_authorizer,
    )

    principal = authority.principal

    def operation(conn,actor_user_id):

        require_unexpired_token(authority)

        result = execute_rejection_operation(
            conn,
            actor_user_id=actor_user_id,
            actor_role=principal.role,
            target_user_id=target_user_id,
            target_role=target_role,
            reason=reason,
        )

        if type(result) is not dict:
            raise RuntimeError("Invalid rejection response")

        if set(result) != {
            "user_id",
            "role",
            "status",
            "approval_status",
            "public_id",
        }:
            raise RuntimeError("Unexpected rejection response")

        if (
            result["user_id"] != str(target_user_id)
            or result["role"] != target_role
            or result["status"] != "DISABLED"
            or result["approval_status"] != "REJECTED"
        ):
            raise RuntimeError("Invalid rejection result")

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
