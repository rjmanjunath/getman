"""Development-only transaction-owned renewed claim records.

No provenance promotion, assignment writes or API activation.
"""
from copy import deepcopy
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.driver_claim_transaction_locator_candidate import discover_and_acquire
from services.driver_claim_locked_records_candidate import compose_records
from services.driver_claim_locked_identity_candidate import compose_identity
from services.driver_claim_concurrency_candidate import verify_concurrency
from backend.auth.historical_claim_authority import bind_renewal_audits

class RenewedClaimRecordsDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise RenewedClaimRecordsDenied("Renewed claim records rejected")

def load_renewed_records(context,principal,payload,clock):
    require(type(context) is TransactionContextV2)
    context.require_active()
    require(type(principal) is dict and callable(clock))
    p=deepcopy(principal)
    require(p.get("role")=="DRIVER")
    request=dict(validate_claim_request(payload))
    require(request["offer_generation"]>0)
    locked=discover_and_acquire(context,p,request,clock)
    records=compose_records(request,locked,clock())
    records=compose_identity(context,p,records,clock)
    records["concurrency"]=verify_concurrency(context,locked,records)
    bound=bind_renewal_audits(
        records["authorizations"],
        records["normalized_receipts"],
        records["events"])
    grants=[g for g in records["authorizations"]
        if g["offer_generation"]==request["offer_generation"]]
    require(len(grants)==1)
    require(len(bound)==len(records["authorizations"]))
    require(all("source_verified" not in r and
        "authorization_committed" not in r for r in bound))
    context.require_active()
    return records,dict(grants[0]),bound
