"""Offline locator revalidation.

Requires fresh database reads under transaction-owned
serialization gates and READ COMMITTED isolation.

This module compares locator identities only.
It does not acquire locks, prove lock ownership,
authorize claims or perform transaction retries.
"""
from types import MappingProxyType
from services.driver_claim_lock_plan_v6_v2_candidate import (
    build_claim_lock_plan,
    ClaimLockPlanDenied,
)

class LocatorRevalidationDenied(RuntimeError):
    pass

class LocatorChanged(LocatorRevalidationDenied):
    pass

def require(condition):
    if condition is not True:
        raise LocatorRevalidationDenied(
            "Invalid locator revalidation input"
        )

def normalize(core, history, session_id):
    require(type(core) in (dict, MappingProxyType))
    require(type(history) in (dict, MappingProxyType))

    try:
        plan = build_claim_lock_plan(
            core, history, session_id
        )
    except ClaimLockPlanDenied as exc:
        raise LocatorRevalidationDenied(
            "Invalid new-claim locator"
        ) from exc

    normalized_core = dict(core)

    normalized_history = {
        key: tuple(sorted(value))
        if type(value) in (list, tuple)
        else value
        for key, value in history.items()
    }

    return normalized_core, normalized_history, plan

def revalidate_locators(
    original_core,
    original_history,
    current_core,
    current_history,
    session_id,
    original_plan,
):
    before_core, before_history, before_plan = normalize(
        original_core, original_history, session_id
    )

    require(type(original_plan) is tuple)
    require(all(type(row) is tuple for row in original_plan))

    # Validate identities strictly before equality comparison.
    # Python considers True equal to integer 1.
    from services.transaction_lock_order_v4_candidate import (
        validate_lock_plan
    )

    try:
        validate_lock_plan(original_plan)
    except ValueError as exc:
        raise LocatorRevalidationDenied(
            "Invalid original lock declaration"
        ) from exc

    require(original_plan == before_plan)

    after_core, after_history, after_plan = normalize(
        current_core, current_history, session_id
    )

    if before_core != after_core:
        raise LocatorChanged("Core locator changed")

    if before_history != after_history:
        raise LocatorChanged("Historical locator changed")

    if before_plan != after_plan:
        raise LocatorChanged("Required lock plan changed")

    return before_plan
