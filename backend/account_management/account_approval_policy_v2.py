"""Role-aware account approval policy.

Pure policy component.
No database connections or writes.
"""

from dataclasses import dataclass


APPROVER_ROLES = frozenset({
    "SUPER_ADMIN",
    "ADMIN",
})

APPROVAL_TARGETS = frozenset({
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})

MAX_ID = (1 << 64) - 1


def valid_id(value):
    return type(value) is int and 1 <= value <= MAX_ID


@dataclass(frozen=True)
class ApprovalDecision:
    target_role: str
    account_status: str
    business_status: str
    membership_status: str | None
    availability_status: str | None


def decide_account_approval(
    *,
    actor_user_id,
    actor_role,
    actor_status,
    target_user_id,
    target_role,
    target_status,
    business_status,
    membership_status=None,
    availability_status=None,
    vendor_status=None,
):

    if not valid_id(actor_user_id):
        raise PermissionError("Invalid approval actor")

    if not valid_id(target_user_id):
        raise ValueError("Invalid target account")

    if (
        type(actor_role) is not str
        or actor_role not in APPROVER_ROLES
    ):
        raise PermissionError("Approval not authorized")

    if actor_status != "ACTIVE":
        raise PermissionError("Inactive approval actor")

    if actor_user_id == target_user_id:
        raise PermissionError("Self approval prohibited")

    if (
        type(target_role) is not str
        or target_role not in APPROVAL_TARGETS
    ):
        raise ValueError("Unsupported approval target")

    if target_status != "PENDING":
        raise ValueError("Account is not pending")

    if business_status != "PENDING":
        raise ValueError("Business approval is not pending")

    if target_role == "VENDOR":

        if any(value is not None for value in (
            membership_status,
            availability_status,
            vendor_status,
        )):
            raise ValueError("Unexpected worker state")

        return ApprovalDecision(
            target_role=target_role,
            account_status="ACTIVE",
            business_status="APPROVED",
            membership_status=None,
            availability_status=None,
        )

    if vendor_status != "APPROVED":
        raise ValueError("Approved vendor required")

    if membership_status != "PENDING":
        raise ValueError("Pending membership required")

    if availability_status != "OFFLINE":
        raise ValueError("Worker must remain offline")

    return ApprovalDecision(
        target_role=target_role,
        account_status="ACTIVE",
        business_status="APPROVED",
        membership_status="ACTIVE",
        availability_status="OFFLINE",
    )
