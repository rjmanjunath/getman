"""Transactional rejection history and audit records."""

import json

from .account_approval_policy_v2 import (
    APPROVER_ROLES,
    valid_id,
)

from .account_rejection_policy_v2 import (
    RejectionDecision,
    validate_rejection_reason,
)

from .locked_approval_target_v2 import LockedApprovalTarget

from .approval_history_v2 import insert_one


def write_rejection_history(
    cursor,
    *,
    target,
    decision,
    actor_user_id,
    actor_role,
    creator_user_id,
):

    if type(target) is not LockedApprovalTarget:
        raise ValueError("Invalid rejection target")

    if type(decision) is not RejectionDecision:
        raise ValueError("Invalid rejection decision")

    if (
        decision.target_role != target.role
        or decision.business_status != "REJECTED"
        or decision.account_status != "DISABLED"
    ):
        raise ValueError("Invalid rejection decision")

    if actor_role not in APPROVER_ROLES:
        raise PermissionError("Rejection not authorized")

    identities = (
        actor_user_id,
        creator_user_id,
        target.user_id,
    )

    if not all(valid_id(uid) for uid in identities):
        raise ValueError("Invalid rejection identity")

    if len(set(identities)) != 3:
        raise PermissionError("Independent rejection required")

    reason = validate_rejection_reason(
        decision.reason
    )

    if target.role == "VENDOR":

        insert_one(
            cursor,
            """
            INSERT INTO vendor_status_history
            (
                vendor_id,
                previous_status,
                new_status,
                reason,
                actor_user_id
            )
            VALUES (%s,'PENDING','REJECTED',%s,%s)
            """,
            (
                target.vendor_id,
                reason,
                actor_user_id,
            ),
        )

    elif target.role in ("DRIVER","TECHNICIAN"):

        insert_one(
            cursor,
            """
            INSERT INTO worker_approval_history
            (
                worker_id,
                previous_status,
                new_status,
                reason,
                actor_user_id
            )
            VALUES (%s,'PENDING','REJECTED',%s,%s)
            """,
            (
                target.worker_id,
                reason,
                actor_user_id,
            ),
        )

    else:
        raise ValueError("Unsupported rejection role")

    details = {
        "source":"ROLE_AWARE_ACCOUNT_MANAGEMENT",
        "actor_role":actor_role,
        "creator_user_id":creator_user_id,
        "target_role":target.role,
        "previous_status":"PENDING",
        "new_status":"DISABLED",
        "business_status":"REJECTED",
        "vendor_id":target.vendor_id,
        "worker_id":target.worker_id,
        "public_id":target.public_id,
        "membership_status":decision.membership_status,
        "availability_status":decision.availability_status,
        "previous_revision":target.revision,
        "new_revision":target.revision+1,
        "reason":reason,
    }

    insert_one(
        cursor,
        """
        INSERT INTO audit_events
        (
            actor_user_id,
            action,
            entity_type,
            entity_id,
            event_details
        )
        VALUES (%s,'ACCOUNT_REJECTED','USER',%s,%s)
        """,
        (
            actor_user_id,
            target.user_id,
            json.dumps(details,separators=(",",":")),
        ),
    )
