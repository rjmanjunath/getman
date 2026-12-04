from datetime import datetime,timezone
from backend.database_transaction import development_connection
from services.reassignment_initial_renewal_execution_candidate import execute_initial
from services.reassignment_renewal_discovery_candidate import discover
from services.reassignment_request_candidate import validate_request,validate_renewal_time

class ReassignmentServiceDenied(RuntimeError):
    pass

def require(condition):
    if not condition:
        raise ReassignmentServiceDenied("Reassignment not eligible")

def clock():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def authorize_reassignment(principal,payload):
    require(principal.get("role") in ("ADMIN","VENDOR"))
    request=validate_request(payload)
    validate_renewal_time(request,clock())
    outcome=execute_initial(
        development_connection,principal,payload,discover,clock)
    require(outcome["outcome"]=="COMMITTED")
    result=dict(outcome["result"])
    result["offer_ids"]=list(result["offer_ids"])
    return result
