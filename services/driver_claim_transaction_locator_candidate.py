"""Transaction-bound claim locator discovery.

Discovery results are hints, never authorization evidence.
Requires trusted connection and shared serialization protocol.
"""
from copy import deepcopy
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.driver_claim_locator_v6_v2_candidate import ClaimLocator
from services.driver_claim_history_locator_v6_candidate import HistoryLocator
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.driver_claim_locked_repository_candidate import acquire_claim_records
from services.transaction_lock_order_v4_candidate import number

class TransactionLocatorDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise TransactionLocatorDenied("Invalid transaction locator")

class TransactionClaimLocator:
    def __init__(self,context,actor_user_id,payload):
        require(type(context) is TransactionContextV2)
        context.require_active()
        self._context=context
        self._actor=number(actor_user_id)
        self._payload=dict(validate_claim_request(payload))
        self._cursor=context.cursor

    def discover(self,context):
        require(context is self._context)
        context.require_active()
        require(context.cursor is self._cursor)

        core=ClaimLocator(self._cursor).discover(
            self._actor,deepcopy(self._payload)
        )
        require(core["actor_user_id"]==self._actor)
        require(core["task_id"]==self._payload["task_id"])

        history=HistoryLocator(self._cursor).discover(
            core["task_id"],core["driver_worker_id"]
        )
        require(history["task_id"]==core["task_id"])
        require(history["driver_worker_id"]==core["driver_worker_id"])
        context.require_active()
        require(context.cursor is self._cursor)

        return deepcopy(dict(core)),deepcopy(dict(history))

def discover_and_acquire(context,principal,payload,clock):
    require(type(principal) is dict)
    require(principal.get("role")=="DRIVER")
    p=deepcopy(principal)
    locator=TransactionClaimLocator(context,p["user_id"],payload)
    core,history=locator.discover(context)
    return acquire_claim_records(
        context,p,core,history,locator.discover,clock
    )
