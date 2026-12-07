"""Authenticated atomic account resubmission service."""

from .lifecycle_ordered_authority_v2 import (
    build_ordered_lifecycle_authorizer,
)

from .resubmission_authority_v2 import (
    build_resubmission_authority,
    require_unexpired_token,
)

from .approval_transaction_v2 import (
    execute_connection_atomic,
)

from .resubmission_operation_v2 import (
    execute_resubmission_operation,
)

from .correction_input_v2 import (
    validate_correction_input,
)

from .account_response_v2 import (
    reference_identifier,
)


MAX_ID = 18446744073709551615


def resubmit_authorized_account_v2(
    *,
    connection_factory,
    verified_claims,
    target_user_id,
    target_role,
    request_data,
    source_authorizer,
):

    if (
        type(target_user_id) is not int
        or not 1 <= target_user_id <= MAX_ID
    ):

        raise ValueError("Invalid target account")

    if target_role not in (
        "VENDOR","DRIVER","TECHNICIAN"
    ):

        raise ValueError("Invalid target role")

    validate_correction_input(
        target_role,
        request_data,
    )

    authority,authorize = build_resubmission_authority(
        verified_claims,
        source_authorizer,
    )

    principal = authority.principal

    allowed = {
        "SUBADMIN":{"VENDOR"},
        "VENDOR":{"DRIVER","TECHNICIAN"},
    }

    if target_role not in allowed.get(
        principal.role,set()
    ):

        raise PermissionError(
            "Resubmission not authorized"
        )

    def operation(conn,actor_user_id):

        require_unexpired_token(authority)

        result = execute_resubmission_operation(
            conn,
            actor_user_id=actor_user_id,
            actor_role=principal.role,
            target_user_id=target_user_id,
            target_role=target_role,
            request_data=request_data,
        )

        if (
            type(result) is not dict
            or set(result) != {
                "user_id",
                "role",
                "status",
                "approval_status",
                "public_id",
            }
            or result["user_id"] != str(target_user_id)
            or result["role"] != target_role
            or result["status"] != "PENDING"
            or result["approval_status"] != "PENDING"
        ):

            raise RuntimeError(
                "Invalid resubmission response"
            )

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
