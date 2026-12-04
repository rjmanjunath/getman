"""Offline transaction-bound renewal lock repository."""
from copy import deepcopy
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.reassignment_renewal_sql_acquisition_candidate import RenewalSQLAcquisition
from services.reassignment_renewal_lock_execution_candidate import execute_locks
from services.reassignment_renewal_locked_accounts_candidate import authenticate
from services.reassignment_renewal_locked_roster_candidate import compose_roster

class RenewalRepositoryDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise RenewalRepositoryDenied("Renewal repository rejected")

def acquire_records(context,principal,core,roster,history,rediscover,clock):
    require(type(context) is TransactionContextV2)
    context.require_active()
    p=deepcopy(principal)
    actor=p["user_id"]
    require(actor==core["actor_user_id"])
    require(p["role"] in ("ADMIN","VENDOR"))
    repo=RenewalSQLAcquisition(context,core["task_id"],actor)
    identity={}; verified=None; vendor_verified=False

    def acquire(resource,key,qualifier):
        nonlocal verified,vendor_verified
        context.require_active()
        if resource not in ("AUTH_REVISION","USER","SESSION"):
            require(verified is not None)
        if resource in ("AUCTION","BID","AWARD","TASK","WORKER",
                        "MEMBERSHIP","ASSIGNMENT","TASK_EVENT","CANCELLATION",
                        "OFFER_GENERATION","AUTHORIZATION","AUTHORITY_EVIDENCE","OFFER"):
            require(vendor_verified)
        row=repo.acquire(resource,key,qualifier)
        if resource=="AUTH_REVISION" or (resource=="USER" and key==actor):
            identity[resource]=deepcopy(row)
        if resource=="SESSION":
            verified=authenticate(context.cursor,p,identity["USER"],
                row,identity["AUTH_REVISION"],clock())
        if resource=="VENDOR":
            require(row["id"]==core["vendor_id"])
            require(row["status"]=="APPROVED")
            if p["role"]=="VENDOR":
                require(row["owner_user_id"]==actor)
            vendor_verified=True
        return row

    def discover():
        require(verified is not None and vendor_verified)
        context.require_active()
        return rediscover(context)

    result=execute_locks(core,roster,history,p["session_id"],acquire,discover)
    require(verified is not None and vendor_verified)
    result["identity"]=verified
    result["roster"]=compose_roster(context.cursor,roster,result["records"])
    context.require_active()
    return result
