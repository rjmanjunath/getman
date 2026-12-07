"""Internal transactional rejection operation."""

from .account_approval_policy_v2 import (
    APPROVER_ROLES,
    valid_id,
)

from .account_rejection_policy_v2 import (
    decide_account_rejection,
    validate_rejection_reason,
)

from .locked_approval_target_v2 import (
    load_locked_approval_target,
)

from .approval_provenance_v2 import (
    validate_approval_provenance,
)

from .account_response_v2 import reference_identifier

from .rejection_status_writer_v2 import (
    write_rejection_status,
)

from .rejection_history_v2 import (
    write_rejection_history,
)


def execute_rejection_operation(
    conn,
    *,
    actor_user_id,
    actor_role,
    target_user_id,
    target_role,
    reason,
):

    reason = validate_rejection_reason(reason)

    if conn.in_transaction is not True:
        raise RuntimeError("Active transaction required")

    if not valid_id(actor_user_id):
        raise PermissionError("Invalid rejection actor")

    if actor_role not in APPROVER_ROLES:
        raise PermissionError("Rejection not authorized")

    with conn.cursor() as cursor:

        target = load_locked_approval_target(
            cursor,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            target_user_id=target_user_id,
            target_role=target_role,
        )

        reference_identifier(
            target.public_id,
            target.role,
        )

        creator_id = validate_approval_provenance(
            cursor,
            target=target,
            actor_user_id=actor_user_id,
        )

        worker = target.role in (
            "DRIVER",
            "TECHNICIAN",
        )

        # These states have already been validated
        # by the locked approval target loader.

        decision = decide_account_rejection(
            reason=reason,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            actor_status="ACTIVE",
            target_user_id=target.user_id,
            target_role=target.role,
            target_status="PENDING",
            business_status="PENDING",
            membership_status=(
                "PENDING" if worker else None
            ),
            availability_status=(
                "OFFLINE" if worker else None
            ),
            vendor_status=(
                "APPROVED" if worker else None
            ),
        )

        result = write_rejection_status(
            cursor,
            target=target,
            decision=decision,
        )

        write_rejection_history(
            cursor,
            target=target,
            decision=decision,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            creator_user_id=creator_id,
        )

    if conn.in_transaction is not True:
        raise RuntimeError("Rejection transaction lost")

    return result
