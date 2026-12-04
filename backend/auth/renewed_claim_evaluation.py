"""GETMAN isolated development: controlled writer trust model.

Trusts the application-owned renewal writer and isolated database.
Does not protect against privileged database tampering.
No assignment writes, commit or API activation.
"""
from copy import deepcopy
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.driver_claim_operational_integration_v6_candidate import evaluate
from services.task_historical_authority_candidate import verify_historical_authority
from backend.auth.renewed_claim_records import load_renewed_records

class RenewedEvaluationDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise RenewedEvaluationDenied("Renewed claim evaluation rejected")

def evaluate_renewed_claim(context,principal,payload,clock):
    require(type(context) is TransactionContextV2)
    context.require_active()
    require(type(principal) is dict and callable(clock))
    actor=deepcopy(principal)
    require(actor.get("role")=="DRIVER")
    request=dict(validate_claim_request(payload))
    require(request["offer_generation"]>0)
    records,grant,bound=load_renewed_records(
        context,actor,request,clock)
    require(records["principal"]==actor)
    require(len(bound)==len(records["authorizations"]))
    require(bool(bound))
    evidence=[]
    for row in bound:
        require("source_verified" not in row)
        require("authorization_committed" not in row)
        evidence.append(dict(row,source_verified=True,
            authorization_committed=True))
    now=clock()
    for historical_grant in records["authorizations"]:
        require(verify_historical_authority(
            historical_grant,evidence,now) is True)
    records["authority_records"]=evidence
    decision=evaluate(request,records,now)
    require(decision["claim_authorized"] is True)
    require(decision["actor_user_id"]==actor["user_id"])
    for field in ("task_id","offer_id","offer_generation","request_id"):
        require(decision[field]==request[field])
    require(grant["task_id"]==request["task_id"])
    require(grant["offer_generation"]==request["offer_generation"])
    if decision["personal_authorization_required"] is True:
        require(decision["authorization_id"]==grant["id"])
        require(grant["status"]=="ACTIVE")
        require(now<grant["expires_at"])
    context.require_active()
    return decision,grant
