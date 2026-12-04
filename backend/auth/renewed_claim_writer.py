"""Development-only renewed claim transaction writer."""
from datetime import timezone
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.driver_claim_replay_v6_candidate import resolve_replay
from services.driver_claim_writer_v6_candidate import execute_writes
from services.driver_claim_mysql_writer_v6_candidate import MySQLClaimWriter
from backend.auth.renewed_claim_evaluation import evaluate_renewed_claim

class RenewedClaimWriteDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise RenewedClaimWriteDenied("Renewed claim rejected")

def write_renewed_claim(tx,principal,payload,clock):
    require(type(tx) is TransactionContextV2)
    tx.require_active()
    request=dict(validate_claim_request(payload))
    require(type(principal) is dict)
    require(principal.get("role")=="DRIVER")
    require(request["offer_generation"]>0)
    decision,grant=evaluate_renewed_claim(
        tx,principal,request,clock)
    cur=tx.cursor
    cur.execute("SELECT id FROM task_offers WHERE task_id=%s "
        "AND offer_generation=%s AND status='PENDING' "
        "AND id<>%s ORDER BY id",
        (request["task_id"],request["offer_generation"],
         request["offer_id"]))
    competing=[row["id"] for row in cur.fetchall()]
    cur.execute("SELECT * FROM driver_claim_receipts "
        "WHERE actor_user_id=%s AND request_id=%s FOR UPDATE",
        (principal["user_id"],request["request_id"]))
    replay=resolve_replay(principal["user_id"],request,
        cur.fetchall(),True)
    require(replay["decision"]=="NEW")
    cur.execute("SELECT expires_at,status FROM task_offers "
        "WHERE id=%s AND task_id=%s AND offer_generation=%s",
        (request["offer_id"],request["task_id"],
         request["offer_generation"]))
    offer=cur.fetchone()
    cur.execute("SELECT expires_at FROM auth_sessions "
        "WHERE session_id=%s AND user_id=%s AND revoked_at IS NULL",
        (principal["session_id"],principal["user_id"]))
    session=cur.fetchone()
    now=clock()
    require(session is not None and now<session["expires_at"])
    require(int(now.replace(tzinfo=timezone.utc).timestamp())
        <principal["expires_at"])
    require(offer is not None and offer["status"]=="PENDING")
    require(now<offer["expires_at"])
    if decision["personal_authorization_required"] is True:
        require(grant["status"]=="ACTIVE")
        require(now<grant["expires_at"])
    tx.require_active()
    result=execute_writes(MySQLClaimWriter(cur),
        decision,replay,grant,competing,now)
    return dict(result,decision="NEW")
