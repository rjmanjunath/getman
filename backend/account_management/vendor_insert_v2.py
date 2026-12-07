"""Policy-aware vendor insertion.

Caller owns the enclosing database transaction.
"""

from .organization_policy_v2 import valid_id

from .account_creation_plan_v2 import (
    AccountCreationPlan,
)




def insert_planned_vendor(
    cursor,
    *,
    user_id,
    plan,
    data,
):

    if not valid_id(user_id):
        raise ValueError("Invalid user identity")

    if (
        type(plan) is not AccountCreationPlan
        or plan.target_role != "VENDOR"
        or plan.decision.target_role != "VENDOR"
        or plan.organization_id is not None
    ):
        raise PermissionError(
            "Invalid vendor creation plan"
        )

    status = plan.decision.vendor_status

    expected = {
        "ACTIVE":"APPROVED",
        "PENDING":"PENDING",
    }

    if expected.get(
        plan.decision.user_status
    ) != status or status not in (
        "APPROVED","PENDING"
    ):
        raise PermissionError(
            "Invalid vendor status"
        )

    cursor.execute(
        """
        INSERT INTO vendors (
            owner_user_id,
            business_name,
            registration_number,
            status
        )
        VALUES (%s,%s,%s,%s)
        """,
        (
            user_id,
            data["business_name"],
            data.get("registration_number"),
            status,
        ),
    )

    if cursor.rowcount != 1:
        raise RuntimeError(
            "Vendor insertion failed"
        )

    vendor_id = cursor.lastrowid

    if not valid_id(vendor_id):
        raise RuntimeError(
            "Invalid inserted vendor identity"
        )

    cursor.execute(
        "SELECT public_id FROM vendors WHERE id=%s",
        (vendor_id,),
    )

    row = cursor.fetchone()

    public_id = (
        row.get("public_id")
        if isinstance(row,dict)
        else row[0] if row else None
    )

    if (
        type(public_id) is not str
        or not public_id.startswith("VENDOR" + "-")
        or len(public_id) > 40
    ):
        raise RuntimeError(
            "Invalid database-generated reference"
        )

    return vendor_id,public_id
