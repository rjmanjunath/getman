"""Policy-aware worker and membership insertion."""

from .organization_policy_v2 import valid_id

from .account_creation_plan_v2 import (
    AccountCreationPlan,
)




def insert_planned_worker(
    cursor,
    *,
    user_id,
    plan,
):

    if not valid_id(user_id):
        raise ValueError("Invalid user identity")

    if type(plan) is not AccountCreationPlan:
        raise PermissionError(
            "Invalid worker creation plan"
        )

    role = plan.target_role

    if (
        role not in ("DRIVER","TECHNICIAN")
        or plan.decision.target_role != role
        or not valid_id(plan.organization_id)
    ):
        raise PermissionError(
            "Invalid worker organization"
        )

    vendor_id = plan.organization_id

    decision = plan.decision

    expected = {
        "ACTIVE":("APPROVED","ACTIVE"),
        "PENDING":("PENDING","PENDING"),
    }

    statuses = (
        decision.worker_approval_status,
        decision.membership_status,
    )

    if (
        expected.get(decision.user_status)
        != statuses
        or decision.availability_status
        != "OFFLINE"
    ):
        raise PermissionError(
            "Invalid worker initial status"
        )

    cursor.execute(
        """
        SELECT id
        FROM vendors
        WHERE id=%s
          AND status='APPROVED'
        FOR UPDATE
        """,
        (vendor_id,),
    )

    rows = cursor.fetchall()

    if len(rows) != 1:
        raise PermissionError(
            "Approved vendor required"
        )

    row = rows[0]

    actual_id = (
        row.get("id")
        if isinstance(row,dict)
        else row[0]
    )

    if (
        not valid_id(actual_id)
        or actual_id != vendor_id
    ):
        raise PermissionError(
            "Vendor identity mismatch"
        )

    cursor.execute(
        """
        INSERT INTO workers (
            user_id,
            worker_type,
            approval_status,
            availability_status
        )
        VALUES (%s,%s,%s,%s)
        """,
        (
            user_id,
            role,
            decision.worker_approval_status,
            decision.availability_status,
        ),
    )

    if cursor.rowcount != 1:
        raise RuntimeError(
            "Worker insertion failed"
        )

    worker_id = cursor.lastrowid

    if not valid_id(worker_id):
        raise RuntimeError(
            "Invalid inserted worker identity"
        )

    cursor.execute(
        """
        INSERT INTO vendor_workers (
            vendor_id,
            worker_id,
            membership_status
        )
        VALUES (%s,%s,%s)
        """,
        (
            vendor_id,
            worker_id,
            decision.membership_status,
        ),
    )

    if cursor.rowcount != 1:
        raise RuntimeError(
            "Worker membership insertion failed"
        )

    cursor.execute(
        "SELECT public_id FROM workers WHERE id=%s",
        (worker_id,),
    )

    row = cursor.fetchone()

    public_id = (
        row.get("public_id")
        if isinstance(row,dict)
        else row[0] if row else None
    )

    if (
        type(public_id) is not str
        or not public_id.startswith(role + "-")
        or len(public_id) > 40
    ):
        raise RuntimeError(
            "Invalid database-generated reference"
        )

    return worker_id,public_id
