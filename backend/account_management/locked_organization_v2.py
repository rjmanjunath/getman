"""Resolve trusted organization inside account transaction."""

from .organization_policy_v2 import (
    valid_id,
    resolve_account_organization,
    WORKER_ROLES,
)

from .creation_policy_v2 import decide_creation


def parse_vendor_row(row):

    if isinstance(row, dict):
        vendor_id = row.get("id")
        status = row.get("status")

    elif isinstance(row, (tuple, list)) and len(row) == 2:
        vendor_id, status = row

    else:
        raise PermissionError("Invalid vendor record")

    if not valid_id(vendor_id):
        raise PermissionError("Invalid vendor identity")

    if status != "APPROVED":
        raise PermissionError("Vendor not approved")

    return vendor_id, status


def resolve_locked_organization(
    cursor,
    *,
    actor_user_id,
    actor_role,
    actor_status,
    target_role,
    requested_vendor_id=None,
):

    if not valid_id(actor_user_id):
        raise PermissionError("Invalid actor identity")

    decide_creation(
        creator_role=actor_role,
        target_role=target_role,
        creator_status=actor_status,
    )

    common = {
        "creator_role": actor_role,
        "creator_status": actor_status,
        "target_role": target_role,
        "requested_vendor_id": requested_vendor_id,
    }

    if target_role not in WORKER_ROLES:
        return resolve_account_organization(**common)

    if actor_role == "VENDOR":

        cursor.execute(
            """
            SELECT id, status
            FROM vendors
            WHERE owner_user_id=%s
            ORDER BY id
            LIMIT 2
            FOR UPDATE
            """,
            (actor_user_id,),
        )

        rows = cursor.fetchall()

        if len(rows) != 1:
            raise PermissionError(
                "Vendor ownership unavailable or ambiguous"
            )

        vendor_id, status = parse_vendor_row(rows[0])

        return resolve_account_organization(
            **common,
            actor_vendor_id=vendor_id,
            actor_vendor_status=status,
        )

    if actor_role == "SUPER_ADMIN":

        if not valid_id(requested_vendor_id):
            raise PermissionError(
                "Approved vendor required"
            )

        cursor.execute(
            """
            SELECT id, status
            FROM vendors
            WHERE id=%s
            FOR UPDATE
            """,
            (requested_vendor_id,),
        )

        row = cursor.fetchone()

        vendor_id, status = parse_vendor_row(row)

        if vendor_id != requested_vendor_id:
            raise PermissionError(
                "Vendor identity mismatch"
            )

        return resolve_account_organization(
            **common,
            target_vendor_status=status,
        )

    raise PermissionError("Organization access denied")
