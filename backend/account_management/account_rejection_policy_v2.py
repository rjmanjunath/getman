"""Account rejection policy for pending accounts."""

from dataclasses import dataclass
import unicodedata

from .account_approval_policy_v2 import (
    decide_account_approval,
)


@dataclass(frozen=True)
class RejectionDecision:

    target_role: str
    account_status: str
    business_status: str
    membership_status: str | None
    availability_status: str | None
    reason: str


def validate_rejection_reason(value):

    if type(value) is not str:
        raise ValueError("Rejection reason required")

    value = value.strip()

    if not 5 <= len(value) <= 1000:
        raise ValueError(
            "Rejection reason must contain 5 to 1000 characters"
        )

    if any(
        unicodedata.category(char).startswith("C")
        for char in value
    ):
        raise ValueError(
            "Invalid characters in rejection reason"
        )

    return value


def decide_account_rejection(
    *,
    reason,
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

    reason = validate_rejection_reason(reason)

    # Reuse the established pending-account
    # authorization and eligibility checks.

    decision = decide_account_approval(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        actor_status=actor_status,
        target_user_id=target_user_id,
        target_role=target_role,
        target_status=target_status,
        business_status=business_status,
        membership_status=membership_status,
        availability_status=availability_status,
        vendor_status=vendor_status,
    )

    worker = decision.target_role in (
        "DRIVER",
        "TECHNICIAN",
    )

    return RejectionDecision(
        target_role=decision.target_role,
        account_status="DISABLED",
        business_status="REJECTED",
        membership_status=(
            "INACTIVE" if worker else None
        ),
        availability_status=(
            "OFFLINE" if worker else None
        ),
        reason=reason,
    )
