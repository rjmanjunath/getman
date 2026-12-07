"""Validate original account creation provenance."""

import json

from .account_approval_policy_v2 import valid_id
from .locked_approval_target_v2 import LockedApprovalTarget


def validate_approval_provenance(
    cursor,
    *,
    target,
    actor_user_id,
):

    if type(target) is not LockedApprovalTarget:
        raise ValueError("Invalid approval target")

    if not valid_id(actor_user_id):
        raise PermissionError("Invalid approval actor")

    cursor.execute(
        """
        SELECT actor_user_id,event_details
        FROM audit_events
        WHERE entity_type='USER'
        AND entity_id=%s
        AND action='ACCOUNT_CREATED'
        ORDER BY id
        """,
        (target.user_id,),
    )

    rows = cursor.fetchall()

    if len(rows) != 1:
        raise ValueError("Invalid creation history")

    creator_id, raw_details = rows[0]

    if not valid_id(creator_id):
        raise ValueError("Invalid creator identity")

    if creator_id in (actor_user_id, target.user_id):
        raise PermissionError(
            "Independent approval required"
        )

    details = json.loads(raw_details)

    if type(details) is not dict:
        raise ValueError("Invalid creation evidence")

    expected_creator = (
        "SUBADMIN"
        if target.role == "VENDOR"
        else "VENDOR"
    )

    expected_organization = (
        None
        if target.role == "VENDOR"
        else target.vendor_id
    )

    checks = (
        details.get("source")
            == "ROLE_AWARE_ACCOUNT_MANAGEMENT",

        details.get("creator_role")
            == expected_creator,

        details.get("target_role")
            == target.role,

        details.get("initial_status")
            == "PENDING",

        details.get("approval_required") is True,

        details.get("approval_role")
            == "ADMIN",

        details.get("organization_id")
            == expected_organization,

        details.get("vendor_id")
            == target.vendor_id,

        details.get("worker_id")
            == target.worker_id,

        details.get("public_id")
            == target.public_id,
    )

    if not all(checks):
        raise ValueError(
            "Creation evidence does not match approval target"
        )

    if target.role in ("DRIVER","TECHNICIAN"):

        cursor.execute("""
            SELECT owner_user_id
            FROM vendors
            WHERE id=%s
            FOR UPDATE
        """,(target.vendor_id,))

        if tuple(cursor.fetchall()) != (
            (creator_id,),
        ):
            raise PermissionError(
                "Account operation not authorized"
            )

    return creator_id
