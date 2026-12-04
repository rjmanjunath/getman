from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from backend.api.auth_identity import current_principal
from backend.api.admin_guard import require_locked_admin

router=APIRouter(prefix="/api/admin/auctions",tags=["Auctions"])

class AuctionCreate(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    device_reference_id:int=Field(gt=0,le=18446744073709551615)
    auction_type:Literal["GAS_FILLING","SERVICE"]
    description:str=Field(min_length=1,max_length=2000)

class AuctionOpen(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    bidding_minutes:int=Field(ge=1,le=1440)

def event(conn,aid,actor,kind):
    result=conn.execute(text(
        "INSERT INTO auction_events(auction_id,actor_user_id,event_type) "
        "VALUES(:aid,:actor,:kind)"),dict(aid=aid,actor=actor,kind=kind))
    if result.rowcount!=1:
        raise RuntimeError("Auction event write failed")

@router.post("",status_code=201)
def create(body:AuctionCreate,principal=Depends(current_principal)):
    from backend.main import development_engine
    args=body.model_dump()
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        actor=require_locked_admin(conn,principal)
        slots=conn.execute(text(
            "SELECT task_type,reserved_task_id FROM device_task_slots "
            "WHERE device_reference_id=:device_reference_id "
            "ORDER BY task_type FOR UPDATE"),args).mappings().all()
        if {s["task_type"] for s in slots}!={"GAS_FILLING","SERVICE"}:
            raise HTTPException(409,"Device slot integrity failure")
        args["aid"]=conn.execute(text(
            "INSERT INTO auctions(device_reference_id,auction_type,description) "
            "VALUES(:device_reference_id,:auction_type,:description)"),args).lastrowid
        day=datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d")
        args["ref"]=f"AUCTION-{day}-{args['aid']:06d}"
        if conn.execute(text("UPDATE auctions SET public_id=:ref WHERE id=:aid"),args).rowcount!=1:
            raise RuntimeError("Auction reference write failed")
        event(conn,args["aid"],actor,"AUCTION_CREATED")
    return {"id":args["aid"],"public_id":args["ref"],"status":"DRAFT"}

@router.post("/{auction_id}/open")
def open_auction(auction_id:int,body:AuctionOpen,principal=Depends(current_principal)):
    from backend.main import development_engine
    if not 1<=auction_id<=18446744073709551615:
        raise HTTPException(422,"Invalid auction ID")
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        actor=require_locked_admin(conn,principal)
        args={"aid":auction_id}
        row=conn.execute(text("SELECT status FROM auctions WHERE id=:aid FOR UPDATE"),args).scalar_one_or_none()
        if row!="DRAFT":
            raise HTTPException(409,"Draft auction required")
        args["now"]=datetime.now(timezone.utc).replace(tzinfo=None)
        args["end"]=args["now"]+timedelta(minutes=body.bidding_minutes)
        result=conn.execute(text(
            "UPDATE auctions SET status='OPEN',opened_at=:now,"
            "bidding_closes_at=:end WHERE id=:aid AND status='DRAFT'"),args)
        if result.rowcount!=1:
            raise RuntimeError("Auction opening conflict")
        event(conn,auction_id,actor,"AUCTION_OPENED")
    return {"id":auction_id,"status":"OPEN",
            "bidding_closes_at":args["end"].isoformat()+"Z"}


from decimal import Decimal
from backend.auth.business_eligibility import business_eligible

class BidRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    bid_amount:str=Field(pattern=r"^[0-9]{1,12}([.][0-9]{1,2})?$")

def require_vendor(conn,principal):
    if principal.role.value!="VENDOR":
        raise HTTPException(403,"Vendor required")
    uid=principal.user_id
    args={"uid":uid,"sid":principal.session.session_id}
    rev=conn.execute(text("SELECT authorization_revision FROM auth_user_revisions WHERE user_id=:uid FOR UPDATE"),args).scalar_one_or_none()
    status=conn.execute(text("SELECT status FROM users WHERE id=:uid FOR UPDATE"),args).scalar_one_or_none()
    roles=conn.execute(text("SELECT r.code FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=:uid"),args).scalars().all()
    session=conn.execute(text("SELECT * FROM auth_sessions WHERE session_id=:sid AND user_id=:uid FOR UPDATE"),args).mappings().first()
    now=datetime.now(timezone.utc).replace(tzinfo=None)
    if (status!="ACTIVE" or tuple(roles)!=("VENDOR",) or session is None
        or session["revoked_at"] is not None or rev!=principal.session.authorization_revision
        or rev!=session["authorization_revision"]
        or not session["issued_at"]<=session["last_activity_at"]<=now<session["expires_at"]):
        raise HTTPException(403,"Vendor authorization denied")
    rows=conn.execute(text("SELECT id,status FROM vendors WHERE owner_user_id=:uid ORDER BY id FOR UPDATE"),args).mappings().all()
    if len(rows)!=1 or rows[0]["status"]!="APPROVED":
        raise HTTPException(403,"Approved vendor required")
    return rows[0]["id"]

vendor_router=APIRouter(prefix="/api/vendor/auctions",tags=["Vendor Auctions"])

@vendor_router.get("")
def discover(principal=Depends(current_principal)):
    from backend.main import development_engine
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        require_vendor(conn,principal)
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        rows=conn.execute(text("SELECT id,public_id,auction_type,description,bidding_closes_at "
            "FROM auctions WHERE status='OPEN' AND bidding_closes_at>:now "
            "ORDER BY id DESC LIMIT 100"),{"now":now}).mappings().all()
        return {"auctions":[dict(r) for r in rows]}

@vendor_router.post("/{auction_id}/bid",status_code=201)
def submit_bid(auction_id:int,body:BidRequest,principal=Depends(current_principal)):
    from backend.main import development_engine
    if not 1<=auction_id<=18446744073709551615:
        raise HTTPException(422,"Invalid auction ID")
    args={"aid":auction_id,"amount":Decimal(body.bid_amount)}
    if args["amount"]<=0:
        raise HTTPException(422,"Positive bid required")
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        args["vid"]=require_vendor(conn,principal)
        row=conn.execute(text("SELECT status,bidding_closes_at FROM auctions WHERE id=:aid FOR UPDATE"),args).mappings().first()
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        if row is None or row["status"]!="OPEN" or row["bidding_closes_at"] is None or now>=row["bidding_closes_at"]:
            raise HTTPException(409,"Auction not accepting bids")
        if conn.execute(text("SELECT id FROM auction_bids WHERE auction_id=:aid AND vendor_id=:vid AND status='SUBMITTED' FOR UPDATE"),args).first():
            raise HTTPException(409,"Vendor already submitted bid")
        bid=conn.execute(text("INSERT INTO auction_bids(auction_id,vendor_id,bid_amount) VALUES(:aid,:vid,:amount)"),args).lastrowid
        event(conn,auction_id,principal.user_id,"BID_SUBMITTED")
    return {"id":bid,"auction_id":auction_id,"status":"SUBMITTED"}

@router.post("/{auction_id}/close")
def close_auction(auction_id:int,principal=Depends(current_principal)):
    from backend.main import development_engine
    if not 1<=auction_id<=18446744073709551615:
        raise HTTPException(422,"Invalid auction ID")
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        actor=require_locked_admin(conn,principal)
        result=conn.execute(text("UPDATE auctions SET status='BIDDING_CLOSED' WHERE id=:aid AND status='OPEN'"),{"aid":auction_id})
        if result.rowcount!=1:
            raise HTTPException(409,"Open auction required")
        event(conn,auction_id,actor,"BIDDING_CLOSED")
    return {"id":auction_id,"status":"BIDDING_CLOSED"}


from services.device_task_contention_candidate import (
    reservation_key,requires_reservation,require_slot_available,ContentionRejected)

class AwardRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    bid_id:int=Field(gt=0,le=18446744073709551615)
    reason:str=Field(min_length=1,max_length=2000)

@router.post("/{auction_id}/award",status_code=201)
def award(auction_id:int,body:AwardRequest,principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value!="ADMIN":
        raise HTTPException(403,"Administrator required")
    if not 1<=auction_id<=18446744073709551615:
        raise HTTPException(422,"Invalid auction ID")
    a={"aid":auction_id,"bid":body.bid_id,"reason":body.reason}
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        def read(sql):
            return conn.execute(text(sql),a).mappings().first()
        def write(sql):
            result=conn.execute(text(sql),a)
            if result.rowcount!=1:
                raise RuntimeError("Award transaction write conflict")
            return result.lastrowid

        a["actor"]=require_locked_admin(conn,principal)
        hint=read("SELECT device_reference_id,auction_type FROM auctions WHERE id=:aid")
        bid=read("SELECT vendor_id FROM auction_bids WHERE id=:bid AND auction_id=:aid")
        if hint is None or bid is None:
            raise HTTPException(404,"Auction or bid missing")
        a.update(did=hint["device_reference_id"],kind=hint["auction_type"],vid=bid["vendor_id"])
        reservation_key(a["did"],a["kind"])
        slot=read("SELECT * FROM device_task_slots WHERE device_reference_id=:did AND task_type=:kind FOR UPDATE")
        if slot is None or any(slot[k] is not None for k in
            ("reserved_task_id","reserved_auction_id","reserved_at")):
            raise HTTPException(409,"Device task-type slot unavailable")
        vendor=read("SELECT status FROM vendors WHERE id=:vid FOR UPDATE")
        if vendor is None or vendor["status"]!="APPROVED":
            raise HTTPException(409,"Vendor not eligible")
        auction=read("SELECT device_reference_id,auction_type,status FROM auctions WHERE id=:aid FOR UPDATE")
        if auction is None or (auction["device_reference_id"],auction["auction_type"],auction["status"])!=(a["did"],a["kind"],"BIDDING_CLOSED"):
            raise HTTPException(409,"Auction not eligible")
        winner=read("SELECT vendor_id,status FROM auction_bids WHERE id=:bid AND auction_id=:aid FOR UPDATE")
        if winner is None or winner["vendor_id"]!=a["vid"] or winner["status"]!="SUBMITTED":
            raise HTTPException(409,"Bid not eligible")
        if read("SELECT id FROM auction_awards WHERE auction_id=:aid FOR UPDATE"):
            raise HTTPException(409,"Existing award requires review")
        a["now"]=datetime.now(timezone.utc).replace(tzinfo=None)
        a["award"]=write("INSERT INTO auction_awards(auction_id,winning_bid_id,winning_vendor_id,status,proposed_by_user_id,approved_by_user_id,approval_reason,decided_at) VALUES(:aid,:bid,:vid,'APPROVED',:actor,:actor,:reason,:now)")
        a["tid"]=write("INSERT INTO tasks(auction_id,award_id,vendor_id,task_type) VALUES(:aid,:award,:vid,:kind)")
        prefix="GAS_TASK" if a["kind"]=="GAS_FILLING" else "SERVICE_TASK"
        day=datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d")
        a["ref"]=f"{prefix}-{day}-{a['tid']:06d}"
        if not requires_reservation("AWAITING_ASSIGNMENT"):
            raise RuntimeError("Reservation policy mismatch")
        try:
            require_slot_available({},a["did"],a["kind"],a["tid"])
        except ContentionRejected:
            raise HTTPException(409,"Reservation policy rejected")
        write("UPDATE tasks SET public_id=:ref WHERE id=:tid")
        write("UPDATE device_task_slots SET reserved_task_id=:tid,reserved_auction_id=:aid,reserved_at=:now WHERE device_reference_id=:did AND task_type=:kind AND reserved_task_id IS NULL AND reserved_auction_id IS NULL AND reserved_at IS NULL")
        write("UPDATE auction_bids SET status='SELECTED' WHERE id=:bid AND status='SUBMITTED'")
        conn.execute(text("UPDATE auction_bids SET status='REJECTED' WHERE auction_id=:aid AND id<>:bid AND status='SUBMITTED'"),a)
        write("UPDATE auctions SET status='AWARDED' WHERE id=:aid AND status='BIDDING_CLOSED'")
        event(conn,auction_id,a["actor"],"AWARD_APPROVED")
        write("INSERT INTO task_events(task_id,actor_user_id,event_type,new_status) VALUES(:tid,:actor,'TASK_CREATED','AWAITING_ASSIGNMENT')")
    return {"auction_id":auction_id,"award_id":a["award"],"task_id":a["tid"],
            "public_id":a["ref"],"status":"AWAITING_ASSIGNMENT"}


@vendor_router.post("/tasks/{task_id}/offers",status_code=201)
def initial_offers(task_id:int,principal=Depends(current_principal)):
    from backend.main import development_engine
    if not 1<=task_id<=18446744073709551615:
        raise HTTPException(422,"Invalid task ID")
    a={"tid":task_id}
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        def rows(sql):
            return conn.execute(text(sql),a).mappings().all()
        def one(sql):
            result=rows(sql)
            return result[0] if len(result)==1 else None
        def write(sql):
            result=conn.execute(text(sql),a)
            if result.rowcount!=1:
                raise RuntimeError("Offer transaction write conflict")
        a["vid"]=require_vendor(conn,principal)
        a["actor"]=principal.user_id
        task=one("SELECT * FROM tasks WHERE id=:tid AND vendor_id=:vid FOR UPDATE")
        if task is None:
            raise HTTPException(404,"Task unavailable")
        if task["task_type"]!="GAS_FILLING" or task["status"]!="AWAITING_ASSIGNMENT":
            raise HTTPException(409,"Pending gas task required")
        a["aid"]=task["auction_id"]
        a["award"]=task["award_id"]
        if not one("SELECT id FROM auction_awards WHERE id=:award AND auction_id=:aid AND winning_vendor_id=:vid AND status='APPROVED'"):
            raise HTTPException(409,"Award identity invalid")
        if not one("SELECT device_reference_id FROM device_task_slots WHERE reserved_task_id=:tid AND reserved_auction_id=:aid AND task_type='GAS_FILLING'"):
            raise HTTPException(409,"Reservation missing")
        for table in ("task_assignments","task_offers","task_offer_generations",
                      "task_driver_cancellations","task_reassignment_authorizations"):
            if rows("SELECT task_id FROM "+table+" WHERE task_id=:tid"):
                raise HTTPException(409,"Initial offer history must be empty")
        roster=rows("SELECT w.id,w.user_id,w.availability_status FROM workers w "
            "JOIN vendor_workers m ON m.worker_id=w.id "
            "JOIN users u ON u.id=w.user_id "
            "WHERE m.vendor_id=:vid AND m.membership_status='ACTIVE' "
            "AND w.worker_type='DRIVER' AND w.approval_status='APPROVED' "
            "AND w.availability_status IN ('AVAILABLE','OFFLINE') "
            "AND u.status='ACTIVE' ORDER BY w.id")
        if not roster:
            raise HTTPException(409,"No eligible drivers")
        for driver in roster:
            roles=conn.execute(text("SELECT r.code FROM user_roles ur JOIN roles r "
                "ON r.id=ur.role_id WHERE ur.user_id=:uid"),
                {"uid":driver["user_id"]}).scalars().all()
            if tuple(roles)!=("DRIVER",):
                raise HTTPException(409,"Driver role integrity failure")
        a["now"]=datetime.now(timezone.utc).replace(tzinfo=None)
        a["end"]=a["now"]+timedelta(minutes=30)
        write("INSERT INTO task_offer_generations(task_id,offer_generation,status,created_at) VALUES(:tid,0,'OPEN',:now)")
        for driver in roster:
            a["wid"]=driver["id"]
            write("INSERT INTO task_offers(task_id,driver_worker_id,status,offered_at,expires_at,offer_generation) VALUES(:tid,:wid,'PENDING',:now,:end,0)")
        write("UPDATE tasks SET status='OFFERED' WHERE id=:tid AND status='AWAITING_ASSIGNMENT'")
        write("INSERT INTO task_events(task_id,actor_user_id,event_type,previous_status,new_status) VALUES(:tid,:actor,'INITIAL_OFFERS_CREATED','AWAITING_ASSIGNMENT','OFFERED')")
    return {"task_id":task_id,"offer_generation":0,"status":"OFFERED",
            "offer_count":len(roster),"expires_at":a["end"].isoformat()+"Z"}


from pydantic import BaseModel,ConfigDict,Field
from backend.api.transaction_principal import transaction_principal
from backend.auth.reassignment_service import (
    authorize_reassignment,ReassignmentServiceDenied)
from services.reassignment_request_candidate import ReassignmentRequestDenied
from services.transaction_authorization_candidate import AuthorizationDenied
from services.reassignment_initial_renewal_loader_candidate import InitialRenewalDenied
from services.reassignment_renewal_discovery_candidate import RenewalDiscoveryDenied

class ReassignmentRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    task_id:int=Field(gt=0,le=2**64-1)
    driver_worker_id:int=Field(gt=0,le=2**64-1)
    expected_generation:int=Field(ge=0,le=2**64-1)
    request_id:str=Field(min_length=1,max_length=128)
    reason:str=Field(min_length=1,max_length=1000)
    expires_at:str=Field(min_length=20,max_length=20)

def renew_assignment(body,principal,role):
    if principal["role"]!=role:
        raise HTTPException(403,"Reassignment authority denied")
    try:
        return authorize_reassignment(principal,body.model_dump())
    except ReassignmentRequestDenied:
        raise HTTPException(422,"Invalid reassignment request") from None
    except AuthorizationDenied:
        raise HTTPException(403,"Reassignment authority denied") from None
    except (InitialRenewalDenied,RenewalDiscoveryDenied):
        raise HTTPException(409,"Reassignment not eligible") from None

@router.post("/tasks/reassignment",status_code=201)
def admin_reassignment(body:ReassignmentRequest,
                       principal=Depends(transaction_principal)):
    return renew_assignment(body,principal,"ADMIN")

@vendor_router.post("/tasks/reassignment",status_code=201)
def vendor_reassignment(body:ReassignmentRequest,
                        principal=Depends(transaction_principal)):
    return renew_assignment(body,principal,"VENDOR")
