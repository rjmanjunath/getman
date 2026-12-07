"""Role-aware account creation audit."""

import json

from .organization_policy_v2 import valid_id

from .creation_policy_v2 import decide_creation

from .account_creation_plan_v2 import (
    AccountCreationPlan,
)


def audit_planned_account(
    cursor,
    *,
    creator_role,
    user_id,
    plan,
    vendor_id=None,
    worker_id=None,
    public_id=None,
):

    if type(plan) is not AccountCreationPlan:
        raise PermissionError(
            "Invalid account creation plan"
        )

    if not valid_id(plan.actor_user_id):
        raise ValueError("Invalid actor identity")

    if not valid_id(user_id):
        raise ValueError("Invalid account identity")

    expected = decide_creation(
        creator_role=creator_role,
        creator_status="ACTIVE",
        target_role=plan.target_role,
    )

    if expected != plan.decision:
        raise PermissionError(
            "Audit creation policy mismatch"
        )

    for value in (vendor_id,worker_id):

        if value is not None and not valid_id(value):
            raise ValueError(
                "Invalid related entity identity"
            )

    if public_id is not None and (
        type(public_id) is not str
        or not 1 <= len(public_id) <= 40
    ):
        raise ValueError("Invalid public reference")

    details = {
        "source":"ROLE_AWARE_ACCOUNT_MANAGEMENT",
        "creator_role":creator_role,
        "target_role":plan.target_role,
        "initial_status":expected.user_status,
        "approval_required":expected.approval_required,
        "approval_role":expected.approval_role,
        "organization_id":plan.organization_id,
        "vendor_id":vendor_id,
        "worker_id":worker_id,
        "public_id":public_id,
    }

    cursor.execute(
        """
        INSERT INTO audit_events (
            actor_user_id,
            action,
            entity_type,
            entity_id,
            event_details
        )
        VALUES (%s,%s,%s,%s,%s)
        """,
        (
            plan.actor_user_id,
            "ACCOUNT_CREATED",
            "USER",
            user_id,
            json.dumps(details),
        ),
    )

    if cursor.rowcount != 1:
        raise RuntimeError(
            "Account creation audit failed"
        )
