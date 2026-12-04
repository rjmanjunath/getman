from datetime import datetime,timezone
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict
from sqlalchemy import text
from backend.api.auth_identity import current_principal

router=APIRouter(prefix="/api/driver",tags=["Driver Tasks"])

class AvailabilityRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    availability_status:Literal["AVAILABLE","OFFLINE"]

def require_driver(conn,principal):
    if principal.role.value!="DRIVER":
        raise HTTPException(403,"Driver required")
    a={"uid":principal.user_id,"sid":principal.session.session_id}
    def one(sql):
        return conn.execute(text(sql),a).mappings().first()
    rev=one("SELECT authorization_revision FROM auth_user_revisions WHERE user_id=:uid FOR UPDATE")
    user=one("SELECT status FROM users WHERE id=:uid FOR UPDATE")
    roles=conn.execute(text("SELECT r.code FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=:uid"),a).scalars().all()
    session=one("SELECT * FROM auth_sessions WHERE session_id=:sid AND user_id=:uid FOR UPDATE")
    now=datetime.now(timezone.utc).replace(tzinfo=None)
    if (rev is None or user is None or user["status"]!="ACTIVE"
        or tuple(roles)!=("DRIVER",) or session is None
        or session["revoked_at"] is not None
        or rev["authorization_revision"]!=principal.session.authorization_revision
        or rev["authorization_revision"]!=session["authorization_revision"]
        or not session["issued_at"]<=session["last_activity_at"]<=now<session["expires_at"]):
        raise HTTPException(403,"Driver authorization denied")
    hint=one("SELECT w.id,m.vendor_id FROM workers w JOIN vendor_workers m ON m.worker_id=w.id WHERE w.user_id=:uid AND m.membership_status='ACTIVE'")
    if hint is None:
        raise HTTPException(403,"Driver membership required")
    a.update(wid=hint["id"],vid=hint["vendor_id"])
    vendor=one("SELECT status FROM vendors WHERE id=:vid FOR UPDATE")
    worker=one("SELECT * FROM workers WHERE id=:wid FOR UPDATE")
    membership=one("SELECT id FROM vendor_workers WHERE worker_id=:wid AND vendor_id=:vid AND membership_status='ACTIVE' FOR UPDATE")
    if (vendor is None or vendor["status"]!="APPROVED"
        or worker is None or worker["user_id"]!=a["uid"]
        or worker["worker_type"]!="DRIVER"
        or worker["approval_status"]!="APPROVED" or membership is None):
        raise HTTPException(403,"Driver eligibility denied")
    return worker,a["vid"]

@router.post("/availability")
def availability(body:AvailabilityRequest,principal=Depends(current_principal)):
    from backend.main import development_engine
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        worker,vid=require_driver(conn,principal)
        a={"wid":worker["id"],"status":body.availability_status,"uid":principal.user_id}
        active=conn.execute(text("SELECT id FROM task_assignments WHERE active_worker_id=:wid FOR UPDATE"),a).first()
        if active or worker["availability_status"]=="BUSY":
            raise HTTPException(409,"Active or busy driver")
        if worker["availability_status"]!=a["status"]:
            conn.execute(text("UPDATE workers SET availability_status=:status WHERE id=:wid"),a)
            conn.execute(text("INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id) VALUES(:uid,'DRIVER_AVAILABILITY_CHANGED','WORKER',:wid)"),a)
    return {"worker_id":a["wid"],"availability_status":a["status"]}

@router.get("/offers")
def offers(principal=Depends(current_principal)):
    from backend.main import development_engine
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        worker,vid=require_driver(conn,principal)
        rows=conn.execute(text("SELECT o.id AS offer_id,o.task_id,o.offer_generation,o.expires_at,t.public_id FROM task_offers o JOIN tasks t ON t.id=o.task_id JOIN task_offer_generations g ON g.task_id=o.task_id AND g.offer_generation=o.offer_generation WHERE o.driver_worker_id=:wid AND t.vendor_id=:vid AND t.status='OFFERED' AND o.status='PENDING' AND g.status='OPEN' AND o.expires_at>:now ORDER BY o.id"),{"wid":worker["id"],"vid":vid,"now":datetime.now(timezone.utc).replace(tzinfo=None)}).mappings().all()
        return {"availability_status":worker["availability_status"],"offers":[dict(r) for r in rows]}


from pydantic import Field
from backend.api.transaction_principal import transaction_principal
from backend.auth.driver_claim_service import claim_initial,ClaimServiceDenied
from backend.auth.driver_claim_replay import ReplayEvidenceDenied
from services.transaction_authorization_candidate import AuthorizationDenied
from services.driver_claim_read_pipeline_candidate import ClaimReadPipelineDenied
from services.driver_claim_identity_v6_candidate import DriverIdentityDenied

class ClaimRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    task_id:int=Field(gt=0,le=18446744073709551615)
    offer_id:int=Field(gt=0,le=18446744073709551615)
    offer_generation:int=Field(ge=0,le=18446744073709551615)
    request_id:str=Field(min_length=1,max_length=128,pattern=r"^[!-~]+$")

@router.post("/offers/accept")
def accept_offer(body:ClaimRequest,principal=Depends(transaction_principal)):
    if principal["role"]!="DRIVER":
        raise HTTPException(403,"Driver required")
    if body.offer_generation!=0:
        raise HTTPException(409,"Renewed generation not enabled")
    try:
        outcome=claim_initial(principal,body.model_dump())
    except AuthorizationDenied:
        raise HTTPException(403,"Claim authority denied") from None
    except (ClaimServiceDenied,ReplayEvidenceDenied,ClaimReadPipelineDenied,DriverIdentityDenied):
        raise HTTPException(409,"Claim not eligible") from None
    if outcome["outcome"]!="COMMITTED":
        raise RuntimeError("Claim commit not confirmed")
    return outcome["result"]


from backend.auth.driver_cancellation_service import (
    cancel_assignment,CancellationServiceDenied)
from backend.auth.driver_cancellation_writer import CancellationWriteDenied
from services.task_cancellation_evidence_candidate import CancellationEvidenceDenied

class CancellationRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    task_id:int=Field(gt=0,le=18446744073709551615)
    assignment_id:int=Field(gt=0,le=18446744073709551615)
    reason:str=Field(min_length=1,max_length=1000)

@router.post("/tasks/cancel")
def cancel_driver_task(body:CancellationRequest,
                       principal=Depends(transaction_principal)):
    if principal["role"]!="DRIVER":
        raise HTTPException(403,"Driver required")
    if not body.reason.strip():
        raise HTTPException(422,"Cancellation reason required")
    try:
        outcome=cancel_assignment(principal,body.task_id,
            body.assignment_id,body.reason.strip())
    except AuthorizationDenied:
        raise HTTPException(403,"Cancellation authority denied") from None
    except (CancellationServiceDenied,ReplayEvidenceDenied):
        raise HTTPException(409,"Cancellation not eligible") from None
    if outcome["outcome"]!="COMMITTED":
        raise RuntimeError("Cancellation commit not confirmed")
    return outcome["result"]
