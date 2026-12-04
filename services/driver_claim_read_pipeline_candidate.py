"""Transaction-owned claim read pipeline.

Initial-generation evaluation only until historical provenance
and shared writer serialization are established.
No writes, commit or automatic retry.
"""
from copy import deepcopy
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.driver_claim_transaction_locator_candidate import discover_and_acquire
from services.driver_claim_locked_records_candidate import compose_records
from services.driver_claim_locked_identity_candidate import compose_identity
from services.driver_claim_concurrency_candidate import verify_concurrency
from services.driver_claim_operational_integration_v6_candidate import evaluate

class ClaimReadPipelineDenied(RuntimeError):
    pass

class HistoricalProvenancePending(ClaimReadPipelineDenied):
    pass

def require(condition):
    if condition is not True:
        raise ClaimReadPipelineDenied("Claim read pipeline rejected")

def evaluate_locked_claim(context,principal,payload,clock):
    require(type(context) is TransactionContextV2)
    context.require_active()
    require(type(principal) is dict and callable(clock))
    p=deepcopy(principal)
    request=dict(validate_claim_request(payload))

    locked=discover_and_acquire(context,p,request,clock)
    records=compose_records(request,locked,clock())
    records=compose_identity(context,p,records,clock)
    records["concurrency"]=verify_concurrency(
        context,locked,records
    )

    if (request["offer_generation"]!=0
        or records["authorizations"]
        or records["normalized_receipts"]
        or records["cancellations"]):
        raise HistoricalProvenancePending(
            "Historical authorization provenance not established"
        )

    records["authority_records"]=[]
    now=clock()
    decision=evaluate(request,records,now)
    require(decision["claim_authorized"] is True)
    require(decision["actor_user_id"]==p["user_id"])
    require(decision["task_id"]==request["task_id"])
    require(decision["offer_id"]==request["offer_id"])
    require(decision["offer_generation"]==0)
    require(decision["request_id"]==request["request_id"])
    context.require_active()
    return decision
