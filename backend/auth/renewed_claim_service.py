"""Isolated development renewed claim transaction service.

Fresh claims and verified active-assignment replay.
"""
from backend.database_transaction import development_connection
from backend.auth.driver_claim_service import clock
from backend.auth.driver_claim_replay import verify_active_replay
from backend.auth.renewed_claim_writer import write_renewed_claim
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.transaction_cursor_lifecycle_v2_candidate import run_transaction

class RenewedClaimServiceDenied(RuntimeError):
    pass

def claim_renewed(principal,payload):
    request=dict(validate_claim_request(payload))
    if type(principal) is not dict or principal.get("role")!="DRIVER":
        raise RenewedClaimServiceDenied("Driver authority required")
    if request["offer_generation"]==0:
        raise RenewedClaimServiceDenied("Renewed generation required")

    state={}

    def authorize(tx):
        state["replay"]=verify_active_replay(tx,principal,request)
        return True

    def operation(tx):
        if state["replay"] is not None:
            return dict(state["replay"],decision="REPLAY")
        return write_renewed_claim(tx,principal,request,clock)

    return run_transaction(development_connection,authorize,operation)
