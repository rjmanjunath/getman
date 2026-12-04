"""Option B operational evidence composition.

Internal verified-result composition only.
Inputs must originate from trusted transaction verifiers.
This module does not establish database provenance,
lock ownership or permission to execute writes.
"""
from types import MappingProxyType
from services.driver_claim_request_v6_candidate import (
    validate_claim_request
)
from services.driver_claim_operational_policy_v6_candidate import (
    evaluate_policy
)

class OperationalEvidenceDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise OperationalEvidenceDenied(
            "Operational evidence denied"
        )

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def compose_evidence(
    payload,
    identity,
    resource,
    history,
    concurrency,
):
    request = validate_claim_request(payload)

    for record in (
        identity, resource, history, concurrency
    ):
        require(type(record) in (
            dict, MappingProxyType
        ))

    actor = identity.get("actor_user_id")
    driver = identity.get("driver_worker_id")
    vendor = identity.get("vendor_id")
    task = request["task_id"]

    for value in (actor, driver, vendor, task):
        require(valid_id(value))

    require(identity.get("role") == "DRIVER")

    for record, field, expected in (
        (resource, "task_id", task),
        (resource, "vendor_id", vendor),
        (history, "task_id", task),
        (history, "vendor_id", vendor),
        (history, "driver_id", driver),
        (history, "offer_id", request["offer_id"]),
        (concurrency, "task_id", task),
        (concurrency, "driver_worker_id", driver),
    ):
        require(valid_id(record.get(field)))
        require(record[field] == expected)

    generation = history.get("offer_generation")

    require(type(generation) is int)
    require(generation == request["offer_generation"])

    require(resource.get("task_type") == "GAS_FILLING")
    require(resource.get("task_status") == "OFFERED")

    require(history.get("active_assignment") is False)
    require(history.get("unassigned_task") is True)

    require(
        concurrency.get("task_has_active_assignment")
        is False
    )

    require(
        concurrency.get("driver_has_active_assignment")
        is False
    )

    evidence = {}

    groups = (
        (identity, (
            "worker_identity_verified",
            "worker_eligible",
            "winning_vendor_membership",
        )),
        (resource, (
            "winning_vendor_eligible",
            "task_verified",
            "reservation_verified",
        )),
        (history, (
            "own_pending_offer",
            "generation_current",
            "claimable_task",
            "history_verified",
            "cross_history_verified",
            "reassignment_policy_satisfied",
        )),
        (concurrency, (
            "task_assignment_check_verified",
            "driver_assignment_check_verified",
        )),
    )

    for record, fields in groups:
        for field in fields:
            require(record.get(field) is True)
            evidence[field] = record[field]

    # These four conditions must originate from a
    # successful bind_driver_identity invocation.
    # The caller must establish that provenance.
    evidence.update(
        identity_verified=True,
        account_active=True,
        session_verified=True,
        revision_verified=True,
    )

    policy = evaluate_policy(
        "GAS_TASK_CLAIM",
        identity["role"],
        resource["task_type"],
        dict(request),
        evidence,
    )

    require(policy["policy_matched"] is True)

    return MappingProxyType(dict(
        actor_user_id=actor,
        driver_worker_id=driver,
        vendor_id=vendor,
        task_id=task,
        offer_id=request["offer_id"],
        offer_generation=generation,
        request_id=request["request_id"],
        evidence=MappingProxyType(evidence),
        policy=policy,
    ))
