"""Transactional account approval history and audit."""

import json

from .account_approval_policy_v2 import valid_id
from .locked_approval_target_v2 import LockedApprovalTarget


def insert_one(cursor, sql, params):

    cursor.execute(sql, params)

    if cursor.rowcount != 1:
        raise RuntimeError("Approval history insertion failed")


def write_approval_history(
    cursor,
    *,
    target,
    actor_user_id,
    actor_role,
    creator_user_id,
):

    if type(target) is not LockedApprovalTarget:
        raise ValueError("Invalid approval target")

    if not all(valid_id(value) for value in (
        actor_user_id,
        creator_user_id,
        target.user_id,
    )):
        raise ValueError("Invalid approval identity")

    if actor_role not in ("SUPER_ADMIN", "ADMIN"):
        raise PermissionError("Unauthorized approval actor")

    if len({
        actor_user_id,
        creator_user_id,
        target.user_id,
    }) != 3:
        raise PermissionError("Independent approval required")

    if target.decision.business_status != "APPROVED":
        raise ValueError("Invalid approval decision")

    reason = "Account approved by authorized administrator"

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
            VALUES (%s,'PENDING','APPROVED',%s,%s)
            """,
            (
                target.vendor_id,
                reason,
                actor_user_id,
            ),
        )

    elif target.role in ("DRIVER", "TECHNICIAN"):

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
            VALUES (%s,'PENDING','APPROVED',%s,%s)
            """,
            (
                target.worker_id,
                reason,
                actor_user_id,
            ),
        )

    else:
        raise ValueError("Unsupported approval role")

    details = {
        "source": "ROLE_AWARE_ACCOUNT_MANAGEMENT",
        "actor_role": actor_role,
        "creator_user_id": creator_user_id,
        "target_role": target.role,
        "previous_status": "PENDING",
        "new_status": "ACTIVE",
        "business_status": "APPROVED",
        "vendor_id": target.vendor_id,
        "worker_id": target.worker_id,
        "public_id": target.public_id,
        "membership_status": target.decision.membership_status,
        "availability_status": target.decision.availability_status,
        "previous_revision": target.revision,
        "new_revision": target.revision + 1,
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
        VALUES (%s,'ACCOUNT_APPROVED','USER',%s,%s)
        """,
        (
            actor_user_id,
            target.user_id,
            json.dumps(details, separators=(",", ":")),
        ),
    )
