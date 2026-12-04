"""Offline V4 new-claim lock plan.

Discovery identities remain untrusted hints.
No SQL execution or lock acquisition occurs here.
All resources require locked revalidation.
"""
from types import MappingProxyType
from services.transaction_lock_order_v4_candidate import (
    lock_key, validate_lock_plan, require_resources
)

class ClaimLockPlanDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise ClaimLockPlanDenied("Invalid V4 claim lock plan")

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def ascii_id(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 128
        and all(33 <= ord(c) <= 126 for c in value)
    )

def identities(values, zero=False):
    require(type(values) in (list, tuple))

    for value in values:
        if zero:
            require(type(value) is int
                    and 0 <= value < 2**64)
        else:
            require(valid_id(value))

    require(len(values) == len(set(values)))
    return tuple(sorted(values))

def build_claim_lock_plan(core, history, session_id):

    require(type(core) in (dict, MappingProxyType))
    require(type(history) in (dict, MappingProxyType))
    require(ascii_id(session_id))

    core_ids = (
        "actor_user_id", "task_id",
        "device_reference_id", "vendor_id",
        "auction_id", "bid_id", "award_id",
        "driver_worker_id", "membership_id",
        "offer_id",
    )

    require(set(core) == set(core_ids) | {
        "offer_generation", "request_id"
    })

    for field in core_ids:
        require(valid_id(core[field]))

    require(ascii_id(core["request_id"]))

    generation = core["offer_generation"]

    require(type(generation) is int
            and 0 <= generation < 2**64)

    groups = (
        ("worker_ids", "WORKER"),
        ("assignment_ids", "ASSIGNMENT"),
        ("event_ids", "TASK_EVENT"),
        ("cancellation_ids", "CANCELLATION"),
        ("authorization_ids", "AUTHORIZATION"),
        ("authority_evidence_ids", "AUTHORITY_EVIDENCE"),
        ("offer_ids", "OFFER"),
    )

    require(set(history) == {
        "task_id", "driver_worker_id",
        "generations", "active_driver_assignment_ids",
    } | {field for field, resource in groups})

    for field in ("task_id", "driver_worker_id"):
        require(valid_id(history[field]))
        require(history[field] == core[field])

    collections = {
        field: identities(history[field])
        for field, resource in groups
    }

    generations = identities(
        history["generations"], zero=True
    )

    require(bool(generations))

    require(all(
        value == index
        for index, value in enumerate(generations)
    ))

    require(generation == generations[-1])

    require(core["driver_worker_id"]
            in collections["worker_ids"])

    require(core["offer_id"]
            in collections["offer_ids"])

    require(len(collections["authorization_ids"])
            == len(collections["authority_evidence_ids"]))

    active = identities(
        history["active_driver_assignment_ids"]
    )

    require(len(active) <= 1)

    require(set(active).issubset(
        collections["assignment_ids"]
    ))

    # New claims cannot proceed with an existing
    # active driver assignment. Replay is separate.
    require(not active)

    actor = core["actor_user_id"]
    task = core["task_id"]

    plan = [
        ("AUTH_REVISION", actor, None),
        ("USER", actor, None),
        ("SESSION", session_id, None),
        ("DEVICE_SLOT",
         core["device_reference_id"], "GAS_FILLING"),
        ("VENDOR", core["vendor_id"], None),
        ("AUCTION", core["auction_id"], None),
        ("BID", core["bid_id"], None),
        ("AWARD", core["award_id"], None),
        ("TASK", task, None),
        ("MEMBERSHIP", core["membership_id"], None),
    ]

    for field, resource in groups:
        plan.extend(
            (resource, identity, None)
            for identity in collections[field]
        )

    plan.extend(
        ("OFFER_GENERATION", task, value)
        for value in generations
    )

    plan.append(
        ("IDEMPOTENCY", actor, core["request_id"])
    )

    plan = tuple(sorted(
        plan, key=lambda row: lock_key(*row)
    ))

    validate_lock_plan(plan)
    require(require_resources(plan, plan))

    return plan
