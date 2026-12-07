"""Prepare account creation under verified transaction authority."""

from dataclasses import dataclass

from .creation_policy_v2 import (
    CreationDecision,
    decide_creation,
)

from .locked_organization_v2 import (
    resolve_locked_organization,
)


@dataclass(frozen=True)
class AccountCreationPlan:

    actor_user_id: int
    target_role: str
    organization_id: int | None
    decision: CreationDecision


def prepare_account_creation(
    cursor,
    *,
    actor_user_id,
    actor_role,
    actor_status,
    target_role,
    validated_data,
):

    if type(validated_data) is not dict:
        raise ValueError("Invalid account information")

    decision = decide_creation(
        creator_role=actor_role,
        target_role=target_role,
        creator_status=actor_status,
    )

    organization_id = resolve_locked_organization(
        cursor,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        actor_status=actor_status,
        target_role=target_role,
        requested_vendor_id=validated_data.get(
            "vendor_id"
        ),
    )

    return AccountCreationPlan(
        actor_user_id=actor_user_id,
        target_role=target_role,
        organization_id=organization_id,
        decision=decision,
    )
