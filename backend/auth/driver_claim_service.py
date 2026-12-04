from datetime import datetime,timezone
from backend.database_transaction import development_connection
from services.transaction_cursor_lifecycle_v2_candidate import run_transaction
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.driver_claim_read_pipeline_candidate import evaluate_locked_claim
from services.driver_claim_replay_v6_candidate import resolve_replay
from services.driver_claim_writer_v6_candidate import execute_writes
from services.driver_claim_mysql_writer_v6_candidate import MySQLClaimWriter

from backend.auth.driver_claim_replay import verify_active_replay

class ClaimServiceDenied(RuntimeError):
    pass

def clock():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def claim_initial(principal,payload):
    request=dict(validate_claim_request(payload))
    if type(principal) is not dict or principal.get("role")!="DRIVER":
        raise ClaimServiceDenied("Driver authority required")
    if request["offer_generation"]!=0:
        raise ClaimServiceDenied("Renewed generation not enabled")
    actor=principal["user_id"]
    state={}

    def authorize(tx):
        state["replay"]=verify_active_replay(tx,principal,request)
        if state["replay"] is not None:
            return True
        state["decision"]=evaluate_locked_claim(tx,principal,request,clock)
        return state["decision"]["claim_authorized"] is True

    def operation(tx):
        if state["replay"] is not None:
            return dict(state["replay"],decision="REPLAY")
        d=state["decision"]
        cur=tx.cursor
        cur.execute("SELECT id FROM task_offers WHERE task_id=%s "
            "AND offer_generation=0 AND status='PENDING' AND id<>%s "
            "ORDER BY id",(request["task_id"],request["offer_id"]))
        competing=[row["id"] for row in cur.fetchall()]
        cur.execute("SELECT * FROM driver_claim_receipts "
            "WHERE actor_user_id=%s AND request_id=%s FOR UPDATE",
            (actor,request["request_id"]))
        replay=resolve_replay(actor,request,cur.fetchall(),True)
        if replay["decision"]!="NEW":
            raise ClaimServiceDenied("Committed replay requires verification")
        now=clock()
        if int(now.replace(tzinfo=timezone.utc).timestamp())>=principal["expires_at"]:
            raise ClaimServiceDenied("Access authority expired")
        cur.execute("SELECT expires_at FROM task_offers WHERE id=%s",
            (request["offer_id"],))
        offer=cur.fetchone()
        if offer is None or now>=offer["expires_at"]:
            raise ClaimServiceDenied("Offer expired")
        return dict(execute_writes(MySQLClaimWriter(cur),
            d,replay,None,competing,now),decision="NEW")

    return run_transaction(development_connection,authorize,operation)
