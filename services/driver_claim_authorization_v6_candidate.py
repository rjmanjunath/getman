
"""Offline Driver Claim V6 authorization composition.

All evidence must originate from trusted transaction
records and verified server-side policy components.

This module validates consistency and authorization
conditions. It does not establish evidence provenance,
acquire locks, execute SQL or assign a driver.
"""

from types import MappingProxyType

from services.driver_claim_request_v6_candidate import (
    validate_claim_request,
)

from services.task_operation_registry_candidate import (
    role_eligible,
)

from services.task_resource_authorization_candidate import (
    authorize_resource,
)


class ClaimAuthorizationDenied(ValueError):
    pass


def require(condition):
    if condition is not True:
        raise ClaimAuthorizationDenied(
            "Driver claim authorization rejected"
        )


def valid_id(value):
    return (
        type(value) is int
        and 1 <= value <= (1 << 64) - 1
    )


def valid_generation(value):
    return (
        type(value) is int
        and 0 <= value <= (1 << 64) - 1
    )


def require_flags(record, fields):
    for field in fields:
        require(record.get(field) is True)


def require_identity(record, field, expected):
    value = record.get(field)
    require(valid_id(value))
    require(value == expected)


def authorize_claim(
    payload,
    identity,
    resource,
    history,
    grants,
    concurrency,
):
    request = validate_claim_request(payload)

    for record in (
        identity, resource, history,
        grants, concurrency,
    ):
        require(type(record) in (
            dict, MappingProxyType
        ))

    identity = dict(identity)
    resource = dict(resource)
    history = dict(history)
    grants = dict(grants)
    concurrency = dict(concurrency)

    task_id = request["task_id"]
    offer_id = request["offer_id"]
    generation = request["offer_generation"]

    actor_id = identity.get("actor_user_id")
    driver_id = identity.get("driver_worker_id")
    vendor_id = identity.get("vendor_id")

    require(valid_id(actor_id))
    require(valid_id(driver_id))
    require(valid_id(vendor_id))

    require(identity.get("role") == "DRIVER")

    require_flags(identity, (
        "worker_identity_verified",
        "winning_vendor_membership",
        "worker_eligible",
    ))

    require_identity(resource, "task_id", task_id)
    require_identity(resource, "vendor_id", vendor_id)

    require(resource.get("task_type") == "GAS_FILLING")
    require(resource.get("task_status") == "OFFERED")

    require_flags(resource, (
        "task_verified",
        "reservation_verified",
        "winning_vendor_eligible",
    ))

    require_identity(history, "task_id", task_id)
    require_identity(history, "vendor_id", vendor_id)
    require_identity(history, "driver_id", driver_id)
    require_identity(history, "offer_id", offer_id)

    require(valid_generation(
        history.get("offer_generation")
    ))

    require(
        history["offer_generation"] == generation
    )

    require_flags(history, (
        "unassigned_task",
        "history_verified",
        "generation_current",
        "own_pending_offer",
        "claimable_task",
        "reassignment_policy_satisfied",
        "cross_history_verified",
    ))

    require(history.get("active_assignment") is False)

    personal_required = history.get(
        "personal_authorization_required"
    )

    personal_valid = history.get(
        "personal_authorization_valid"
    )

    previously_cancelled = history.get(
        "previously_cancelled"
    )

    renewal_verified = history.get(
        "renewal_verified"
    )

    for value in (
        personal_required,
        personal_valid,
        previously_cancelled,
        renewal_verified,
    ):
        require(type(value) is bool)

    require(personal_required == previously_cancelled)
    require(personal_valid == personal_required)

    require(renewal_verified == (generation > 0))

    if personal_required:
        require(renewal_verified)

    require("authorization_id" in history)

    authorization_id = history["authorization_id"]

    if personal_required:
        require(valid_id(authorization_id))
    else:
        require(authorization_id is None)

    require_identity(grants, "actor_user_id", actor_id)
    require_identity(grants, "task_id", task_id)

    require(
        grants.get("operation") == "GAS_TASK_CLAIM"
    )

    require_flags(grants, (
        "identity_verified",
        "session_verified",
        "revision_verified",
        "permission_granted",
        "device_granted",
        "fields_granted",
        "fields_safe",
    ))

    require_identity(
        concurrency, "task_id", task_id
    )

    require_identity(
        concurrency, "driver_worker_id", driver_id
    )

    require_flags(concurrency, (
        "task_assignment_check_verified",
        "driver_assignment_check_verified",
    ))

    require(
        concurrency.get("task_has_active_assignment")
        is False
    )

    require(
        concurrency.get("driver_has_active_assignment")
        is False
    )

    evidence = dict(
        identity_verified=True,
        task_verified=True,
        session_verified=True,
        revision_verified=True,
        fields_safe=True,
        permission_granted=True,
        device_granted=True,
        fields_granted=True,
        reservation_verified=True,
        worker_identity_verified=True,
        worker_eligible=True,
        winning_vendor_membership=True,
        own_pending_offer=True,
        generation_current=True,
        claimable_task=True,
        reassignment_policy_satisfied=True,
        winning_vendor_eligible=True,
    )

    require(
        authorize_resource(
            "GAS_TASK_CLAIM",
            "DRIVER",
            "GAS_FILLING",
            evidence,
            role_eligible,
        ) is True
    )

    return MappingProxyType(dict(
        operation="GAS_TASK_CLAIM",
        actor_user_id=actor_id,
        driver_worker_id=driver_id,
        vendor_id=vendor_id,
        task_id=task_id,
        offer_id=offer_id,
        offer_generation=generation,
        request_id=request["request_id"],
        authorization_id=authorization_id,
        personal_authorization_required=personal_required,
        claim_authorized=True,
    ))
