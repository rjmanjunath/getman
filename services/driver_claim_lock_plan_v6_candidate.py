
"""Offline Driver Claim V6 explicit lock planner.

Returns ordered resource declarations, not normalized
sorting keys. Does not acquire database locks.

Repository completeness, missing-row protection,
historical evidence provenance and implicit database
locks remain integration requirements.
"""

from services.transaction_lock_order_v3_candidate import (
    lock_key,
    validate_lock_plan,
    require_resources,
)


class ClaimLockPlanDenied(ValueError):
    pass


def require(condition):
    if condition is not True:
        raise ClaimLockPlanDenied(
            "Invalid driver claim lock plan"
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


def valid_ascii(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 128
        and all(33 <= ord(c) <= 126 for c in value)
    )


SINGLE_IDS = (
    "actor_user_id",
    "device_reference_id",
    "vendor_id",
    "auction_id",
    "bid_id",
    "award_id",
    "task_id",
    "driver_worker_id",
    "membership_id",
    "offer_id",
)

COLLECTIONS = {
    "assignment_ids": "ASSIGNMENT",
    "cancellation_ids": "CANCELLATION",
    "authorization_ids": "AUTHORIZATION",
    "offer_ids": "OFFER",
}

REQUIRED_FIELDS = frozenset(
    SINGLE_IDS + tuple(COLLECTIONS) + (
        "session_id",
        "request_id",
        "offer_generation",
        "generations",
    )
)


def build_claim_lock_plan(locator):
    require(type(locator) is dict)
    require(set(locator) == REQUIRED_FIELDS)

    for field in SINGLE_IDS:
        require(valid_id(locator[field]))

    require(valid_ascii(locator["session_id"]))
    require(valid_ascii(locator["request_id"]))

    require(valid_generation(
        locator["offer_generation"]
    ))

    for field in COLLECTIONS:
        values = locator[field]

        require(type(values) in (list, tuple))
        require(all(valid_id(v) for v in values))
        require(len(values) == len(set(values)))

    generations = locator["generations"]

    require(type(generations) in (list, tuple))
    require(len(generations) > 0)

    require(all(
        valid_generation(v) for v in generations
    ))

    require(len(generations) == len(set(generations)))

    ordered = sorted(generations)

    require(ordered == list(range(len(ordered))))

    require(
        locator["offer_generation"] == ordered[-1]
    )

    require(
        locator["offer_id"] in locator["offer_ids"]
    )

    task = locator["task_id"]
    actor = locator["actor_user_id"]

    declarations = [
        ("AUTH_REVISION", actor, None),
        ("USER", actor, None),
        ("SESSION", locator["session_id"], None),

        (
            "DEVICE_SLOT",
            locator["device_reference_id"],
            "GAS_FILLING",
        ),

        ("VENDOR", locator["vendor_id"], None),
        ("AUCTION", locator["auction_id"], None),
        ("BID", locator["bid_id"], None),
        ("AWARD", locator["award_id"], None),
        ("TASK", task, None),

        (
            "WORKER",
            locator["driver_worker_id"],
            None,
        ),

        (
            "MEMBERSHIP",
            locator["membership_id"],
            None,
        ),
    ]

    for field, resource in COLLECTIONS.items():
        for identity in locator[field]:
            declarations.append(
                (resource, identity, None)
            )

    for generation in ordered:
        declarations.append((
            "OFFER_GENERATION",
            task,
            generation,
        ))

    declarations.append((
        "IDEMPOTENCY",
        actor,
        locator["request_id"],
    ))

    plan = tuple(sorted(
        declarations,
        key=lambda item: lock_key(*item),
    ))

    normalized = validate_lock_plan(plan)

    require(normalized == tuple(
        lock_key(*item) for item in plan
    ))

    return plan
