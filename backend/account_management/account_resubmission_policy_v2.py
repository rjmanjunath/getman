"""Rejected account correction and resubmission policy."""

from dataclasses import dataclass

from .account_approval_policy_v2 import valid_id


@dataclass(frozen=True)
class ResubmissionDecision:

    target_role: str
    account_status: str
    business_status: str
    membership_status: str | None
    availability_status: str | None


def decide_account_resubmission(
    *,
    actor_user_id,
    actor_role,
    actor_status,
    creator_user_id,
    target_user_id,
    target_role,
    target_status,
    business_status,
    rejection_verified,
    membership_status=None,
    availability_status=None,
    actor_vendor_id=None,
    target_vendor_id=None,
    vendor_status=None,
):

    identities = (
        actor_user_id,
        creator_user_id,
        target_user_id,
    )

    if not all(valid_id(uid) for uid in identities):
        raise ValueError("Invalid account identity")

    if actor_user_id != creator_user_id:
        raise PermissionError("Original creator required")

    if actor_user_id == target_user_id:
        raise PermissionError("Self-resubmission denied")

    if actor_status != "ACTIVE":
        raise PermissionError("Active creator required")

    if rejection_verified is not True:
        raise PermissionError("Verified rejection required")

    if target_status != "DISABLED":
        raise ValueError("Invalid account state")

    if business_status != "REJECTED":
        raise ValueError("Invalid business state")

    if target_role == "VENDOR":

        if actor_role != "SUBADMIN":
            raise PermissionError("Subadmin creator required")

        if not valid_id(target_vendor_id):
            raise ValueError("Invalid vendor identity")

        if any(value is not None for value in (
            membership_status,
            availability_status,
            actor_vendor_id,
            vendor_status,
        )):
            raise ValueError("Unexpected vendor state")

        return ResubmissionDecision(
            target_role="VENDOR",
            account_status="PENDING",
            business_status="PENDING",
            membership_status=None,
            availability_status=None,
        )

    if target_role not in ("DRIVER","TECHNICIAN"):
        raise ValueError("Unsupported resubmission role")

    if actor_role != "VENDOR":
        raise PermissionError("Vendor creator required")

    if not (
        valid_id(actor_vendor_id)
        and valid_id(target_vendor_id)
    ):
        raise ValueError("Invalid vendor identity")

    if actor_vendor_id != target_vendor_id:
        raise PermissionError("Cross-vendor access denied")

    if vendor_status != "APPROVED":
        raise PermissionError("Approved vendor required")

    if membership_status != "INACTIVE":
        raise ValueError("Invalid membership state")

    if availability_status != "OFFLINE":
        raise ValueError("Worker must remain offline")

    return ResubmissionDecision(
        target_role=target_role,
        account_status="PENDING",
        business_status="PENDING",
        membership_status="PENDING",
        availability_status="OFFLINE",
    )
