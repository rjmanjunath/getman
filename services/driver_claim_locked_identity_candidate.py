"""Transaction-bound identity and concurrency composition.

Requires completed trusted lock acquisition and rediscovery.
No writes, commit or historical provenance promotion.
"""
from copy import deepcopy
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.driver_claim_identity_reader_v6_candidate import epoch
from services.transaction_authorization_candidate import authorize_locked
from services.task_assignment_evidence_candidate import verify_assignments
from services.transaction_lock_order_v4_candidate import number

class LockedIdentityDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise LockedIdentityDenied("Locked identity rejected")

def compose_identity(context,principal,records,clock):
    require(type(context) is TransactionContextV2)
    context.require_active()
    require(type(principal) is dict and type(records) is dict)
    require(callable(clock))
    p=deepcopy(principal)
    r=deepcopy(records)
    actor=number(p["user_id"])
    require(p["role"]=="DRIVER")
    raw=r["raw_account"]
    session_row=r["raw_session"]
    revision_row=r["raw_revision"]
    require(number(raw["id"])==actor)
    require(number(revision_row["user_id"])==actor)
    revision=number(revision_row["authorization_revision"])

    cursor=context.cursor
    cursor.execute(
        "SELECT r.code FROM user_roles ur "
        "JOIN roles r ON r.id=ur.role_id "
        "WHERE ur.user_id=%s ORDER BY ur.role_id",(actor,))
    roles=cursor.fetchall()
    require(type(roles) in (list,tuple))
    require(len(roles)==1 and roles[0]=={"code":"DRIVER"})

    now=clock()
    current=epoch(now)
    epoch(session_row["issued_at"])
    expiry=epoch(session_row["expires_at"])
    require(session_row["issued_at"]<=now<session_row["expires_at"])
    account=dict(id=actor,user_id=actor,status=raw["status"],
                 roles=("DRIVER",))
    session=dict(session_id=session_row["session_id"],
                 user_id=session_row["user_id"],
                 revision=session_row["authorization_revision"],
                 revoked=session_row["revoked_at"] is not None,
                 expires_at=expiry)
    require(authorize_locked(p,account,session,revision,current) is True)

    workers=[w for w in r["workers"] if w["user_id"]==actor]
    require(len(workers)==1)
    worker=workers[0]
    driver=number(worker["id"])
    require(worker["worker_type"]=="DRIVER")
    require(r["membership"]["worker_id"]==driver)
    task=r["task"]
    task_id=number(task["id"])
    assignments=r["assignments"]
    evidence=verify_assignments(task_id,driver,task["task_type"],assignments)
    require(evidence["unassigned_task"] is True)
    require(evidence["active_assignment"] is False)
    require(not any(a["worker_id"]==driver and a["status"]=="ACTIVE"
                    for a in assignments))
    context.require_active()
    r.update(principal=p,account=account,session=session,
             revision=revision,worker=worker)
    return r
