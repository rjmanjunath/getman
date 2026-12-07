from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from backend.api.auth_identity import current_principal
from backend.api.admin_guard import require_locked_admin
from backend.auth.passwords_candidate import hash_password, validate_new_password
from backend.auth.user_lock_initialization import initialize_user_lock

router = APIRouter(prefix="/api/admin/workers", tags=["Workers"])

class WorkerRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    username: str = Field(min_length=3,max_length=100)
    email: str = Field(min_length=5,max_length=255)
    password: str = Field(repr=False)
    full_name: str = Field(min_length=1,max_length=200)
    worker_type: Literal["DRIVER","TECHNICIAN"]
    vendor_id: int = Field(gt=0,le=18446744073709551615)

@router.post("",status_code=201)
def register(body: WorkerRegistration, principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value!="ADMIN":
        raise HTTPException(403,"Administrator required")
    try:
        validate_new_password(body.password)
    except ValueError:
        raise HTTPException(422,"Invalid password") from None
    args=body.model_dump(exclude={"password"})
    args["hash"]=hash_password(body.password)
    try:
        with development_engine().execution_options(
                isolation_level="READ COMMITTED").begin() as conn:
            args["actor"]=require_locked_admin(conn,principal)
            vendor=conn.execute(text("SELECT status FROM vendors "
                "WHERE id=:vendor_id FOR UPDATE"),args).scalar_one_or_none()
            if vendor!="APPROVED":
                raise HTTPException(409,"Approved vendor required")
            args["uid"]=conn.execute(text("INSERT INTO users"
                "(username,email,password_hash,full_name,status) VALUES"
                "(:username,:email,:hash,:full_name,'PENDING')"),args).lastrowid
            conn.execute(text("INSERT INTO user_roles(user_id,role_id) "
                "VALUES(:uid,(SELECT id FROM roles WHERE code=:worker_type))"),args)
            conn.execute(text("INSERT INTO auth_user_revisions(user_id) VALUES(:uid)"),args)
            initialize_user_lock(conn, args["uid"])
            args["wid"]=conn.execute(text("INSERT INTO workers(user_id,worker_type) "
                "VALUES(:uid,:worker_type)"),args).lastrowid
            day=datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d")
            args["ref"]=f"{body.worker_type}-{day}-{args['wid']:06d}"
            conn.execute(text("UPDATE workers SET public_id=:ref WHERE id=:wid"),args)
            conn.execute(text("INSERT INTO vendor_workers(vendor_id,worker_id) "
                "VALUES(:vendor_id,:wid)"),args)
            conn.execute(text("INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id) "
                "VALUES(:actor,'WORKER_REGISTERED','WORKER',:wid)"),args)
    except IntegrityError:
        raise HTTPException(409,"Worker registration conflict")
    return {"id":args["wid"],"public_id":args["ref"],"status":"PENDING"}


@router.get("")
def list_workers(principal=Depends(current_principal)):
    from backend.main import development_engine
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        require_locked_admin(conn,principal)
        rows=conn.execute(text("SELECT w.id,w.public_id,w.worker_type,"
            "w.approval_status,w.availability_status,u.full_name,"
            "m.vendor_id,m.membership_status FROM workers w "
            "JOIN users u ON u.id=w.user_id JOIN vendor_workers m "
            "ON m.worker_id=w.id ORDER BY w.id DESC LIMIT 100")).mappings().all()
        return {"workers":[dict(r) for r in rows]}

@router.post("/{worker_id}/approve")
def approve_worker(worker_id:int,principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value!="ADMIN":
        raise HTTPException(403,"Administrator required")
    if not 1<=worker_id<=18446744073709551615:
        raise HTTPException(422,"Invalid worker ID")
    with development_engine().execution_options(isolation_level="READ COMMITTED").begin() as conn:
        args={"wid":worker_id}
        hint=conn.execute(text("SELECT w.user_id,m.vendor_id,m.id AS mid "
            "FROM workers w JOIN vendor_workers m ON m.worker_id=w.id "
            "WHERE w.id=:wid AND m.membership_status='PENDING'"),args).mappings().all()
        if len(hint)!=1:
            raise HTTPException(409,"Pending membership required")
        args.update(dict(hint[0]))
        args["uid"]=args["user_id"]
        for uid in sorted({principal.user_id,args["uid"]}):
            if conn.execute(text("SELECT authorization_revision FROM auth_user_revisions "
                "WHERE user_id=:uid FOR UPDATE"),{"uid":uid}).scalar_one_or_none() is None:
                raise HTTPException(409,"Missing revision")
        for uid in sorted({principal.user_id,args["uid"]}):
            conn.execute(text("SELECT id FROM users WHERE id=:uid FOR UPDATE"),{"uid":uid}).all()
        args["actor"]=require_locked_admin(conn,principal)
        owner=conn.execute(text("SELECT status FROM users WHERE id=:uid"),args).scalar_one()
        roles=conn.execute(text("SELECT r.code FROM user_roles ur JOIN roles r "
            "ON r.id=ur.role_id WHERE ur.user_id=:uid"),args).scalars().all()
        vendor=conn.execute(text("SELECT status FROM vendors WHERE id=:vendor_id FOR UPDATE"),args).scalar_one_or_none()
        worker=conn.execute(text("SELECT * FROM workers WHERE id=:wid FOR UPDATE"),args).mappings().first()
        members=conn.execute(text("SELECT * FROM vendor_workers WHERE worker_id=:wid "
            "ORDER BY id FOR UPDATE"),args).mappings().all()
        if (owner!="PENDING" or vendor!="APPROVED" or worker is None
            or worker["user_id"]!=args["uid"] or worker["approval_status"]!="PENDING"
            or worker["availability_status"]!="OFFLINE"
            or tuple(roles)!=(worker["worker_type"],) or len(members)!=1
            or members[0]["id"]!=args["mid"] or members[0]["vendor_id"]!=args["vendor_id"]
            or members[0]["membership_status"]!="PENDING"):
            raise HTTPException(409,"Worker approval conflict")
        for sql in (
            "UPDATE users SET status='ACTIVE' WHERE id=:uid AND status='PENDING'",
            "UPDATE auth_user_revisions SET authorization_revision=authorization_revision+1 WHERE user_id=:uid",
            "UPDATE workers SET approval_status='APPROVED' WHERE id=:wid AND approval_status='PENDING'",
            "UPDATE vendor_workers SET membership_status='ACTIVE' WHERE id=:mid AND membership_status='PENDING'",
            "INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id) "
            "VALUES(:actor,'WORKER_APPROVED','WORKER',:wid)",
        ):
            if conn.execute(text(sql),args).rowcount!=1:
                raise RuntimeError("Worker approval write conflict")
    return {"id":worker_id,"status":"APPROVED","availability":"OFFLINE"}
