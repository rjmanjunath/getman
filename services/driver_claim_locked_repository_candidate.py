"""Transaction-owned driver claim lock integration."""

from copy import deepcopy
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.driver_claim_sql_acquisition_v5_candidate import ClaimSQLAcquisitionV5
from services.driver_claim_lock_execution_v2_candidate import execute_lock_plan
from services.driver_claim_identity_reader_v6_candidate import epoch
from services.transaction_authorization_candidate import authorize_locked

class LockedRepositoryDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise LockedRepositoryDenied("Locked repository rejected")

def acquire_claim_records(context,principal,core,history,rediscover,clock):
    require(type(context) is TransactionContextV2)
    context.require_active()
    require(type(principal) is dict)
    require(callable(rediscover) and callable(clock))

    p=deepcopy(principal)
    actor=p["user_id"]
    sid=p["session_id"]
    require(p["role"]=="DRIVER")
    require(actor==core["actor_user_id"])

    repository=ClaimSQLAcquisitionV5(context,core["task_id"],actor)
    identity={}
    verified=False

    def authenticate():
        revision=identity["AUTH_REVISION"]["authorization_revision"]
        user=identity["USER"]
        row=identity["SESSION"]
        cursor=context.cursor
        cursor.execute(
            "SELECT r.code FROM user_roles ur "
            "JOIN roles r ON r.id=ur.role_id "
            "WHERE ur.user_id=%s ORDER BY ur.role_id",
            (actor,)
        )
        roles=cursor.fetchall()
        require(type(roles) in (list,tuple))
        require(len(roles)==1)
        require(roles[0]=={"code":"DRIVER"})

        now=clock()
        now_epoch=epoch(now)
        epoch(row["issued_at"])
        expiry=epoch(row["expires_at"])
        require(row["issued_at"]<=now<row["expires_at"])

        account=dict(id=actor,user_id=actor,
                     status=user["status"],roles=("DRIVER",))
        session=dict(session_id=row["session_id"],
                     user_id=row["user_id"],
                     revision=row["authorization_revision"],
                     revoked=row["revoked_at"] is not None,
                     expires_at=expiry)
        require(authorize_locked(
            p,account,session,revision,now_epoch
        ) is True)
        context.require_active()

    def acquire(resource,key,qualifier):
        nonlocal verified
        context.require_active()
        if resource not in ("AUTH_REVISION","USER","SESSION"):
            require(verified)
        row=repository.acquire(resource,key,qualifier)
        if resource in ("AUTH_REVISION","USER","SESSION"):
            identity[resource]=deepcopy(row)
        if resource=="SESSION":
            authenticate()
            verified=True
        return row

    def discover():
        require(verified)
        context.require_active()
        result=rediscover(context)
        context.require_active()
        return result

    result=execute_lock_plan(core,history,sid,acquire,discover)
    require(verified)
    context.require_active()
    return result
