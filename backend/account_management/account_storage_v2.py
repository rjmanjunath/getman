"""Atomic account storage operation.

Caller must provide a verified creation plan
inside an active database transaction.
"""

from .account_creation_plan_v2 import (
    AccountCreationPlan,
)

from .creation_policy_v2 import decide_creation

from .user_insert_v2 import insert_planned_user

from .security_insert_v2 import (
    insert_account_security,
)

from .vendor_insert_v2 import (
    insert_planned_vendor,
)

from .worker_insert_v2 import (
    insert_planned_worker,
)

from .account_audit_v2 import (
    audit_planned_account,
)

from .organization_policy_v2 import valid_id


def store_planned_account(
    cursor,
    *,
    creator_role,
    plan,
    data,
    password_hash,
    common_profile_writer,
    role_profile_writer,
):

    if type(plan) is not AccountCreationPlan:
        raise PermissionError(
            "Authorized creation plan required"
        )

    if not valid_id(plan.actor_user_id):
        raise PermissionError(
            "Invalid account creator"
        )

    expected = decide_creation(
        creator_role=creator_role,
        creator_status="ACTIVE",
        target_role=plan.target_role,
    )

    if expected != plan.decision:
        raise PermissionError(
            "Account creation policy mismatch"
        )

    role = plan.target_role

    is_worker = role in (
        "DRIVER",
        "TECHNICIAN",
    )

    if is_worker:

        if not valid_id(plan.organization_id):
            raise PermissionError(
                "Worker organization required"
            )

    elif plan.organization_id is not None:

        raise PermissionError(
            "Unexpected account organization"
        )

    if not callable(common_profile_writer):
        raise TypeError(
            "Common profile writer required"
        )

    if not callable(role_profile_writer):
        raise TypeError(
            "Role profile writer required"
        )

    user_id = insert_planned_user(
        cursor,
        plan=plan,
        data=data,
        password_hash=password_hash,
    )

    insert_account_security(
        cursor,
        user_id=user_id,
        role=role,
    )

    common_profile_writer(
        cursor,
        user_id=user_id,
        organization_id=plan.organization_id,
        data=data,
    )

    vendor_id = None
    worker_id = None
    public_id = None

    if role == "VENDOR":

        vendor_id,public_id = (
            insert_planned_vendor(
                cursor,
                user_id=user_id,
                plan=plan,
                data=data,
            )
        )

    elif is_worker:

        vendor_id = plan.organization_id

        worker_id,public_id = (
            insert_planned_worker(
                cursor,
                user_id=user_id,
                plan=plan,
            )
        )

    role_profile_writer(
        cursor,
        role=role,
        vendor_id=vendor_id,
        worker_id=worker_id,
        data=data,
    )

    audit_planned_account(
        cursor,
        creator_role=creator_role,
        user_id=user_id,
        plan=plan,
        vendor_id=vendor_id,
        worker_id=worker_id,
        public_id=public_id,
    )

    return {
        "user_id":user_id,
        "role":role,
        "status":expected.user_status,
        "approval_required":(
            expected.approval_required
        ),
        "approval_role":expected.approval_role,
        "vendor_id":vendor_id,
        "worker_id":worker_id,
        "public_id":public_id,
    }
