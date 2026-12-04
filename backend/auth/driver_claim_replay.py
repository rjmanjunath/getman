from datetime import datetime,timezone
from services.driver_claim_replay_v6_candidate import resolve_replay
from services.transaction_authorization_candidate import authorize_locked

class ReplayEvidenceDenied(ValueError):
    pass

def require(condition):
    if not condition:
        raise ReplayEvidenceDenied("Committed claim evidence invalid")

def epoch(value):
    return int(value.replace(tzinfo=timezone.utc).timestamp())

def verify_active_replay(tx,principal,payload):
    tx.require_active()
    cur=tx.cursor
    uid=principal["user_id"]
    sid=principal["session_id"]
    def one(sql,args):
        cur.execute(sql,args)
        rows=cur.fetchall()
        require(len(rows)<=1)
        return rows[0] if rows else None
    rev=one("SELECT authorization_revision FROM auth_user_revisions WHERE user_id=%s FOR UPDATE",(uid,))
    user=one("SELECT id,status FROM users WHERE id=%s FOR UPDATE",(uid,))
    session=one("SELECT * FROM auth_sessions WHERE session_id=%s AND user_id=%s FOR UPDATE",(sid,uid))
    require(rev and user and session)
    cur.execute("SELECT r.code FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=%s",(uid,))
    roles=tuple(r["code"] for r in cur.fetchall())
    def authority():
        now=int(datetime.now(timezone.utc).timestamp())
        require(principal["role"]=="DRIVER")
        require(authorize_locked(principal,
            dict(user_id=uid,status=user["status"],roles=roles),
            dict(user_id=uid,session_id=sid,
                 revision=session["authorization_revision"],
                 revoked=session["revoked_at"] is not None,
                 expires_at=epoch(session["expires_at"])),
            rev["authorization_revision"],now) is True)
    authority()
    hint=one("SELECT * FROM driver_claim_receipts WHERE actor_user_id=%s AND request_id=%s",(uid,payload["request_id"]))
    if hint is None:
        return None
    replay=resolve_replay(uid,payload,[hint],True)
    tid=payload["task_id"]
    wid=hint["driver_worker_id"]
    aid=replay["assignment_id"]
    task=one("SELECT * FROM tasks WHERE id=%s",(tid,))
    require(task and task["task_type"]=="GAS_FILLING")
    auction=one("SELECT * FROM auctions WHERE id=%s",(task["auction_id"],))
    require(auction and auction["auction_type"]=="GAS_FILLING")
    slot=one("SELECT * FROM device_task_slots WHERE device_reference_id=%s AND task_type='GAS_FILLING' FOR UPDATE",(auction["device_reference_id"],))
    require(slot and slot["reserved_task_id"]==tid and slot["reserved_auction_id"]==auction["id"] and slot["reserved_at"] is not None)
    vid=task["vendor_id"]
    vendor=one("SELECT status FROM vendors WHERE id=%s FOR UPDATE",(vid,))
    require(vendor and vendor["status"]=="APPROVED")
    locked_auction=one("SELECT * FROM auctions WHERE id=%s FOR UPDATE",(auction["id"],))
    require(locked_auction==auction and auction["status"]=="AWARDED")
    award=one("SELECT * FROM auction_awards WHERE id=%s",(task["award_id"],))
    require(award and award["auction_id"]==auction["id"] and award["winning_vendor_id"]==vid)
    bid=one("SELECT * FROM auction_bids WHERE id=%s FOR UPDATE",(award["winning_bid_id"],))
    require(bid and bid["auction_id"]==auction["id"] and bid["vendor_id"]==vid and bid["status"]=="SELECTED")
    locked_award=one("SELECT * FROM auction_awards WHERE id=%s FOR UPDATE",(award["id"],))
    require(locked_award==award and award["status"]=="APPROVED")
    locked=one("SELECT * FROM tasks WHERE id=%s FOR UPDATE",(tid,))
    require(locked==task and locked["status"]=="ASSIGNED")
    worker=one("SELECT * FROM workers WHERE id=%s FOR UPDATE",(wid,))
    require(worker and worker["user_id"]==uid and worker["worker_type"]=="DRIVER" and worker["approval_status"]=="APPROVED" and worker["availability_status"]=="BUSY")
    member=one("SELECT id FROM vendor_workers WHERE vendor_id=%s AND worker_id=%s AND membership_status='ACTIVE' FOR UPDATE",(vid,wid))
    require(member)
    assignment=one("SELECT * FROM task_assignments WHERE id=%s FOR UPDATE",(aid,))
    require(assignment and assignment["task_id"]==tid and assignment["worker_id"]==wid and assignment["status"]=="ACTIVE" and assignment["assignment_method"]=="DRIVER_ACCEPTANCE")
    if payload["offer_generation"]>0:
        from backend.auth.historical_claim_authority import bind_renewal_audits
        from services.task_historical_locked_receipt_reader_candidate import LockedReceiptReader
        from services.task_historical_authority_candidate import verify_historical_authority
        cur.execute("SELECT * FROM task_events WHERE task_id=%s "
            "ORDER BY id FOR UPDATE",(tid,))
        historical_events=list(cur.fetchall())
        cur.execute("SELECT * FROM task_driver_cancellations "
            "WHERE task_id=%s ORDER BY id FOR UPDATE",(tid,))
        historical_cancellations=list(cur.fetchall())
    generation=one("SELECT * FROM task_offer_generations WHERE task_id=%s AND offer_generation=%s FOR UPDATE",(tid,payload["offer_generation"]))
    require(generation and generation["status"]=="CLOSED")
    if payload["offer_generation"]>0:
        grant=one("SELECT * FROM task_reassignment_authorizations "
            "WHERE task_id=%s AND offer_generation=%s FOR UPDATE",
            (tid,payload["offer_generation"]))
        require(grant and grant["vendor_id"]==vid)
        require(grant["authorized_at"]==generation["created_at"])
        require(grant["closed_at"]<=assignment["assigned_at"])
        if grant["driver_worker_id"]==wid:
            require(grant["status"]=="CONSUMED")
            require(grant["consumed_assignment_id"]==aid)
            require(grant["closed_at"]==assignment["assigned_at"])
            require(grant["authorized_at"]<=assignment["assigned_at"]
                <grant["expires_at"])
        else:
            require(grant["status"] in ("SUPERSEDED","EXPIRED"))
            require(grant["consumed_assignment_id"] is None)
            if grant["status"]=="SUPERSEDED":
                require(grant["closed_at"]==assignment["assigned_at"])
                require(assignment["assigned_at"]<grant["expires_at"])
            else:
                require(grant["expires_at"]<=grant["closed_at"])
            cur.execute("SELECT COUNT(*) AS n FROM task_driver_cancellations "
                "WHERE task_id=%s AND driver_worker_id=%s",(tid,wid))
            require(cur.fetchone()["n"]==0)
    if payload["offer_generation"]>0:
        cur.execute("SELECT * FROM task_reassignment_authorizations "
            "WHERE task_id=%s ORDER BY id FOR UPDATE",(tid,))
        historical_grants=list(cur.fetchall())
        current=payload["offer_generation"]
        require(len(historical_grants)==current)
        require(sorted(g["offer_generation"] for g in historical_grants)
            ==list(range(1,current+1)))
        require([g for g in historical_grants
            if g["offer_generation"]==current]==[grant])
        for previous in historical_grants:
            require(previous["task_id"]==tid)
            require(previous["vendor_id"]==vid)
            if previous["offer_generation"]<current:
                require(previous["status"] in ("EXPIRED","SUPERSEDED","REVOKED","CONSUMED"))
                require(previous["closed_at"] is not None)
                require(previous["closed_at"]<=grant["authorized_at"])
        matches=[c for c in historical_cancellations
            if c["id"]==grant["cancellation_id"]]
        require(len(matches)==1)
        cancellation=matches[0]
        require(cancellation["task_id"]==tid)
        require(cancellation["vendor_id"]==vid)
        require(cancellation["driver_worker_id"]==grant["driver_worker_id"])
        require(cancellation["cancelled_at"]<=grant["authorized_at"])
        require(cancellation["assignment_id"]!=aid)
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        reader=LockedReceiptReader(cur)
        receipts=reader.load(tid,historical_grants,
            reader.discover(tid),now)
        bound=bind_renewal_audits(
            historical_grants,receipts,historical_events)
        require(len(bound)==len(historical_grants))
        evidence=[]
        for row in bound:
            require("source_verified" not in row)
            require("authorization_committed" not in row)
            evidence.append(dict(row,source_verified=True,
                authorization_committed=True))
        for historical_grant in historical_grants:
            require(verify_historical_authority(
                historical_grant,evidence,now) is True)
    offer=one("SELECT * FROM task_offers WHERE id=%s FOR UPDATE",(payload["offer_id"],))
    require(offer and offer["task_id"]==tid and offer["driver_worker_id"]==wid and offer["offer_generation"]==payload["offer_generation"] and offer["status"]=="ACCEPTED")
    require(offer["accepted_at"]==assignment["assigned_at"]==generation["closed_at"])
    receipt=one("SELECT * FROM driver_claim_receipts WHERE actor_user_id=%s AND request_id=%s FOR UPDATE",(uid,payload["request_id"]))
    require(receipt==hint)
    if payload["offer_generation"]>0:
        require(receipt["committed_at"]==assignment["assigned_at"])
    authority()
    return dict(task_id=tid,assignment_id=aid,driver_worker_id=wid,
                offer_generation=payload["offer_generation"])
