"""Verify creation and rejection evidence before resubmission."""

import json

from .account_approval_policy_v2 import valid_id

from .locked_resubmission_target_v2 import (
    LockedResubmissionTarget,
    one,
)

from .account_resubmission_policy_v2 import (
    decide_account_resubmission,
)


def parse_details(raw):

    details = json.loads(raw)

    if type(details) is not dict:

        raise ValueError("Invalid lifecycle evidence")

    return details


def validate_resubmission_provenance(cursor,*,target):

    if type(target) is not LockedResubmissionTarget:

        raise ValueError("Invalid resubmission target")

    creator_id,raw_creation = one(
        cursor,
        """
        SELECT actor_user_id,event_details
        FROM audit_events
        WHERE entity_type='USER'
        AND entity_id=%s
        AND action='ACCOUNT_CREATED'
        """,
        (target.user_id,),
    )

    if not valid_id(creator_id):

        raise ValueError("Invalid creator identity")

    if creator_id != target.actor_user_id:

        raise PermissionError("Original creator required")

    created = parse_details(raw_creation)

    expected_organization = (
        None
        if target.role == "VENDOR"
        else target.vendor_id
    )

    creation_checks = (
        created.get("source")
            == "ROLE_AWARE_ACCOUNT_MANAGEMENT",

        created.get("creator_role")
            == target.actor_role,

        created.get("target_role")
            == target.role,

        created.get("initial_status")
            == "PENDING",

        created.get("approval_required") is True,

        created.get("approval_role")
            == "ADMIN",

        created.get("organization_id")
            == expected_organization,

        created.get("vendor_id")
            == target.vendor_id,

        created.get("worker_id")
            == target.worker_id,

        created.get("public_id")
            == target.public_id,
    )

    if not all(creation_checks):

        raise ValueError("Creation evidence mismatch")

    action,reviewer_id,raw_rejection = one(
        cursor,
        """
        SELECT action,actor_user_id,event_details
        FROM audit_events
        WHERE entity_type='USER'
        AND entity_id=%s
        AND action IN (
            'ACCOUNT_CREATED',
            'ACCOUNT_APPROVED',
            'ACCOUNT_REJECTED',
            'ACCOUNT_RESUBMITTED'
        )
        ORDER BY id DESC
        LIMIT 1
        """,
        (target.user_id,),
    )

    if action != "ACCOUNT_REJECTED":

        raise ValueError("Latest rejection required")

    if not valid_id(reviewer_id):

        raise ValueError("Invalid reviewer identity")

    if reviewer_id in (
        creator_id,target.user_id
    ):

        raise PermissionError("Independent rejection required")

    rejected = parse_details(raw_rejection)

    reason = rejected.get("reason")

    if type(reason) is not str or not reason.strip():

        raise ValueError("Rejection reason unavailable")

    previous_revision = rejected.get("previous_revision")
    new_revision = rejected.get("new_revision")

    if not all(valid_id(value) for value in (
        previous_revision,new_revision
    )):

        raise ValueError("Invalid rejection revision")

    rejection_checks = (
        rejected.get("creator_user_id")
            == creator_id,

        rejected.get("target_role")
            == target.role,

        rejected.get("public_id")
            == target.public_id,

        new_revision == target.revision,

        previous_revision+1 == new_revision,
    )

    if not all(rejection_checks):

        raise ValueError("Rejection evidence mismatch")

    if target.role == "VENDOR":

        history = one(
            cursor,
            """
            SELECT previous_status,new_status,
                   reason,actor_user_id
            FROM vendor_status_history
            WHERE vendor_id=%s
            ORDER BY id DESC
            LIMIT 1
            """,
            (target.vendor_id,),
        )

    else:

        history = one(
            cursor,
            """
            SELECT previous_status,new_status,
                   reason,actor_user_id
            FROM worker_approval_history
            WHERE worker_id=%s
            ORDER BY id DESC
            LIMIT 1
            """,
            (target.worker_id,),
        )

    if history != (
        "PENDING","REJECTED",reason,reviewer_id
    ):

        raise ValueError("Rejection history mismatch")

    worker = target.role != "VENDOR"

    decision = decide_account_resubmission(
        actor_user_id=target.actor_user_id,
        actor_role=target.actor_role,
        actor_status="ACTIVE",
        creator_user_id=creator_id,
        target_user_id=target.user_id,
        target_role=target.role,
        target_status="DISABLED",
        business_status="REJECTED",
        rejection_verified=True,
        membership_status="INACTIVE" if worker else None,
        availability_status="OFFLINE" if worker else None,
        actor_vendor_id=target.actor_vendor_id,
        target_vendor_id=target.vendor_id,
        vendor_status=target.vendor_status,
    )

    return decision
