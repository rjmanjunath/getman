"""Offline V4 new-claim lock execution coordinator.

Repository callbacks must use one active transaction.
No replay, commit, retry or provenance promotion occurs here.
"""

from copy import deepcopy
from types import MappingProxyType
from services.driver_claim_lock_plan_v6_v2_candidate import build_claim_lock_plan
from services.driver_claim_locator_revalidation_v6_candidate import revalidate_locators
from services.transaction_lock_progress_candidate import LockProgress
from services.transaction_lock_order_v4_candidate import LOCK_RANKS

class ClaimLockExecutionDenied(RuntimeError):
    pass

class ClaimReplayRequired(ClaimLockExecutionDenied):
    """Existing receipt requires a separate replay transaction."""
    pass

def require(condition):
    if condition is not True:
        raise ClaimLockExecutionDenied("Claim lock execution rejected")

def execute_lock_plan(core,history,session_id,acquire,rediscover):
    require(type(core) in (dict,MappingProxyType))
    require(type(history) in (dict,MappingProxyType))
    require(callable(acquire) and callable(rediscover))

    before_core=deepcopy(dict(core))
    before_history=deepcopy(dict(history))
    plan=build_claim_lock_plan(
        before_core,before_history,session_id
    )
    progress=LockProgress(plan)
    records={}

    def lock(item):
        def operation():
            row=acquire(*item)
            require(type(row) is dict)

            if item[0]=="IDEMPOTENCY":
                if row:
                    raise ClaimReplayRequired(
                        "Existing claim receipt requires replay verification"
                    )
                return {}

            require(bool(row))
            return deepcopy(row)
        records[item]=progress.acquire(*item,operation)

    def revalidate():
        current=rediscover()
        require(type(current) is tuple and len(current)==2)
        require(revalidate_locators(
            before_core,before_history,
            current[0],current[1],session_id,plan
        )==plan)

    try:
        for item in plan:
            if LOCK_RANKS[item[0]]<=LOCK_RANKS["MEMBERSHIP"]:
                lock(item)

        progress.require_acquired("TASK",before_core["task_id"])
        progress.require_acquired("WORKER",before_core["driver_worker_id"])
        progress.require_acquired("MEMBERSHIP",before_core["membership_id"])
        revalidate()

        for item in plan:
            if LOCK_RANKS[item[0]]>LOCK_RANKS["MEMBERSHIP"]:
                lock(item)

        progress.require_complete()
        revalidate()

        return MappingProxyType(dict(
            plan=plan,
            records=MappingProxyType(records),
            receipt_absent=True,
        ))
    finally:
        progress.close()
