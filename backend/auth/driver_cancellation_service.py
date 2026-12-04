from datetime import datetime,timezone
from backend.database_transaction import development_connection
from services.transaction_cursor_lifecycle_v2_candidate import run_transaction
from backend.auth.driver_claim_replay import verify_active_replay
from backend.auth.driver_cancellation_writer import write_cancellation
from services.task_cancellation_evidence_candidate import valid_id,valid_reason

class CancellationServiceDenied(RuntimeError):
    pass

def require(condition):
    if not condition:
        raise CancellationServiceDenied("Cancellation not eligible")

def cancel_assignment(principal,task_id,assignment_id,reason):
    require(principal["role"]=="DRIVER")
    require(valid_id(task_id) and valid_id(assignment_id))
    require(valid_reason(reason))
    state={}

    def authorize(tx):
        tx.require_active()
        cur=tx.cursor
        uid=principal["user_id"]
        cur.execute("""SELECT * FROM driver_claim_receipts
            WHERE actor_user_id=%s AND task_id=%s AND assignment_id=%s""",
            (uid,task_id,assignment_id))
        rows=cur.fetchall()
        require(len(rows)==1)
        receipt=rows[0]
        require(receipt["offer_generation"]==0)
        payload=dict(task_id=task_id,offer_id=receipt["offer_id"],
            offer_generation=0,request_id=receipt["request_id"])
        verified=verify_active_replay(tx,principal,payload)
        require(verified and verified["assignment_id"]==assignment_id)
        state.update(verified)
        return True

    def operation(tx):
        cur=tx.cursor
        def one(sql,args):
            cur.execute(sql,args)
            rows=cur.fetchall()
            require(len(rows)==1)
            return rows[0]
        task=one("SELECT * FROM tasks WHERE id=%s",(task_id,))
        assignment=one("SELECT * FROM task_assignments WHERE id=%s",(assignment_id,))
        worker=one("SELECT * FROM workers WHERE id=%s",(state["driver_worker_id"],))
        for sql in (
            "SELECT COUNT(*) AS n FROM task_driver_cancellations WHERE task_id=%s",
            "SELECT COUNT(*) AS n FROM task_reassignment_authorizations WHERE task_id=%s",
            "SELECT COUNT(*) AS n FROM task_offer_generations WHERE task_id=%s AND status='OPEN'",
            "SELECT COUNT(*) AS n FROM task_offers WHERE task_id=%s AND status='PENDING'",
        ):
            require(one(sql,(task_id,))["n"]==0)
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        require(principal["expires_at"]>int(now.replace(tzinfo=timezone.utc).timestamp()))
        return write_cancellation(tx,task,assignment,worker,
            principal["user_id"],reason,now)

    return run_transaction(development_connection,authorize,operation)
