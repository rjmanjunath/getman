"""Internal approval operation.

Requires an existing authenticated transaction.
Does not independently authorize or commit.
"""

from .account_approval_policy_v2 import (
    APPROVER_ROLES,
    valid_id,
)

from .locked_approval_target_v2 import (
    load_locked_approval_target,
)

from .approval_provenance_v2 import (
    validate_approval_provenance,
)

from .approval_status_writer_v2 import (
    write_approval_status,
)

from .approval_token_revocation_v2 import (
    revoke_approval_refresh_tokens,
)

from .approval_history_v2 import (
    write_approval_history,
)

from .account_response_v2 import reference_identifier


def execute_approval_operation(
    conn,
    *,
    actor_user_id,
    actor_role,
    target_user_id,
    target_role,
):

    if conn.in_transaction is not True:
        raise RuntimeError("Active transaction required")

    if not valid_id(actor_user_id):
        raise PermissionError("Invalid approval actor")

    if actor_role not in APPROVER_ROLES:
        raise PermissionError("Approval not authorized")

    with conn.cursor() as cursor:

        target = load_locked_approval_target(
            cursor,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            target_user_id=target_user_id,
            target_role=target_role,
        )

        # Validate reference structure before any status writes.
        reference_identifier(target.public_id, target.role)

        if not target.public_id.startswith(target.role + "-"):
            raise ValueError("Public reference role mismatch")

        creator_id = validate_approval_provenance(
            cursor,
            target=target,
            actor_user_id=actor_user_id,
        )

        result = write_approval_status(
            cursor,
            target=target,
        )

        revoke_approval_refresh_tokens(
            cursor,
            target_user_id=target.user_id,
        )

        write_approval_history(
            cursor,
            target=target,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            creator_user_id=creator_id,
        )

    if conn.in_transaction is not True:
        raise RuntimeError("Approval transaction lost")

    return result
