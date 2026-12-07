"""Execute account correction and resubmission atomically."""

from .locked_resubmission_target_v2 import (
    load_locked_resubmission_target,
)

from .resubmission_provenance_v2 import (
    validate_resubmission_provenance,
)

from .correction_writer_v2 import (
    write_account_corrections,
)

from .resubmission_status_writer_v2 import (
    write_resubmission_status,
)

from .resubmission_history_v2 import (
    write_resubmission_history,
)

from .correction_input_v2 import (
    validate_correction_input,
)


def execute_resubmission_operation(
    conn,
    *,
    actor_user_id,
    actor_role,
    target_user_id,
    target_role,
    request_data,
):

    if conn.in_transaction is not True:

        raise RuntimeError(
            "Active transaction required"
        )

    validate_correction_input(
        target_role,
        request_data,
    )

    with conn.cursor() as cursor:

        target = load_locked_resubmission_target(
            cursor,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            target_user_id=target_user_id,
            target_role=target_role,
        )

        decision = validate_resubmission_provenance(
            cursor,
            target=target,
        )

        changed_fields = write_account_corrections(
            cursor,
            target=target,
            request_data=request_data,
        )

        result = write_resubmission_status(
            cursor,
            target=target,
            decision=decision,
        )

        write_resubmission_history(
            cursor,
            target=target,
            changed_fields=changed_fields,
        )

        if result != {
            "user_id":str(target.user_id),
            "role":target.role,
            "status":"PENDING",
            "approval_status":"PENDING",
            "public_id":target.public_id,
        }:

            raise RuntimeError(
                "Invalid resubmission response"
            )

    if conn.in_transaction is not True:

        raise RuntimeError(
            "Transaction ended unexpectedly"
        )

    return result
