"""Initial renewal loader. Duplicate requests fail closed pending replay."""
from services.reassignment_request_candidate import validate_request
from services.reassignment_renewal_locked_repository_v2_candidate import acquire_verified_records
from services.reassignment_renewal_record_composition_candidate import compose_identity
from services.reassignment_renewal_history_composition_candidate import compose_history

class InitialRenewalDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise InitialRenewalDenied("Initial renewal loader rejected")

SQL=("SELECT id FROM task_reassignment_authorizations "
     "WHERE authorized_by_user_id=%s AND request_id=%s")

def load_initial(context,principal,payload,core,roster,history,rediscover,clock):
    request=validate_request(payload)
    require(core["expected_generation"]==request["expected_generation"])
    for field in ("task_id","driver_worker_id","request_id"):
        require(core[field]==request[field])
    require(core["actor_user_id"]==principal["user_id"])
    context.require_active()
    result=acquire_verified_records(context,principal,core,roster,history,rediscover,clock)
    identity=compose_identity(principal,core,result)
    if request["expected_generation"]==0:
        historical=compose_history(core,result,identity)
    else:
        from backend.auth.renewal_history_composition import compose_history as compose_verified_history
        historical=compose_verified_history(core,result,identity,clock())
    context.require_active()
    cursor=context.cursor
    cursor.execute(SQL,(principal["user_id"],request["request_id"]))
    rows=cursor.fetchall()
    require(type(rows) in (list,tuple) and len(rows)==0)
    context.require_active()
    return dict(identity=identity,history=historical,
                roster=result["roster"],replay_rows=[])
