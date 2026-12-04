from fastapi import Response
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from backend.api.auth_identity import current_principal
from backend.api.vendor_guard_candidate import require_vendor_actor
from backend.auth.passwords_candidate import hash_password
from backend.auth.user_lock_initialization import initialize_user_lock

from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
class VendorSafeRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        async def safe(request):
            try:
                response = await handler(request)
                response.headers["Cache-Control"] = "no-store"
                return response
            except RequestValidationError:
                return JSONResponse(status_code=422, content={"detail":"Invalid vendor request"}, headers={"Cache-Control":"no-store"})
        return safe
router = APIRouter(prefix="/api/admin/vendors", tags=["Vendors"], route_class=VendorSafeRoute)

from backend.api.vendor_registration_candidate import VendorRegistration

@router.post("",status_code=201)
def register(body: VendorRegistration, principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value not in ("ADMIN","SUPER_ADMIN","SUBADMIN"):
        raise HTTPException(403,"Administrator required")
    if len(body.password.encode("utf-8")) > 72:
        raise HTTPException(422,"Invalid password length")
    args = body.model_dump(exclude={"password"})
    args["password_hash"] = hash_password(body.password)
    engine = development_engine().execution_options(isolation_level="READ COMMITTED")
    try:
        with engine.begin() as conn:
            args["actor"] = require_vendor_actor(conn,principal,create=True)
            args["uid"] = conn.execute(text(
                "INSERT INTO users(username,email,password_hash,full_name,phone,status) "
                "VALUES(:username,:email,:password_hash,:full_name,:phone,'PENDING')"
                ),args).lastrowid
            conn.execute(text("INSERT INTO user_roles(user_id,role_id) "
                "VALUES(:uid,(SELECT id FROM roles WHERE code='VENDOR'))"),args)
            conn.execute(text("INSERT INTO auth_user_revisions(user_id) VALUES(:uid)"),args)
            initialize_user_lock(conn, args["uid"])
            args["vid"] = conn.execute(text(
                "INSERT INTO vendors(owner_user_id,business_name,registration_number) "
                "VALUES(:uid,:business_name,:registration_number)"),args).lastrowid
            conn.execute(text("INSERT INTO vendor_status_history(vendor_id,previous_status,new_status,reason,actor_user_id) VALUES(:vid,NULL,'PENDING','Registration',:actor)"),args)
            day = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d")
            args["ref"] = f"VENDOR-{day}-{args['vid']:06d}"
            conn.execute(text("UPDATE vendors SET public_id=:ref WHERE id=:vid"),args)
            conn.execute(text("INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id) "
                "VALUES(:actor,'VENDOR_REGISTERED','VENDOR',:vid)"),args)
    except IntegrityError:
        raise HTTPException(409,"Registration conflict")
    return {"id":str(args["vid"]),"public_id":args["ref"],"status":"PENDING"}


@router.get("")
def list_vendors(principal=Depends(current_principal), search: str = "", before_id: int = 0):
    if len(search)>100 or before_id<0 or before_id>(1<<64)-1: raise HTTPException(422,"Invalid filter")
    from backend.main import development_engine
    engine = development_engine().execution_options(isolation_level="READ COMMITTED")
    with engine.begin() as conn:
        require_vendor_actor(conn,principal)
        rows = conn.execute(text(
            "SELECT id,public_id,owner_user_id,business_name,"
            "registration_number,status,created_at "
            "FROM vendors WHERE (:before=0 OR id<:before) AND "
            "(:search='' OR LOCATE(:search,business_name)>0 OR LOCATE(:search,public_id)>0) "
            "ORDER BY id DESC LIMIT 100"
        ), {"before":before_id,"search":search}).mappings().all()
        return {"vendors":[{**dict(row), "id":str(row["id"]), "owner_user_id":str(row["owner_user_id"])} for row in rows]}

@router.post("/{vendor_id}/approve")
def approve_vendor(vendor_id: int, principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value not in ("ADMIN","SUPER_ADMIN"):
        raise HTTPException(403,"Vendor approval denied")
    if not 1 <= vendor_id <= (1 << 64)-1:
        raise HTTPException(422,"Invalid vendor ID")
    engine = development_engine().execution_options(isolation_level="READ COMMITTED")
    with engine.begin() as conn:
        args={"vid":vendor_id}
        hint=conn.execute(text(
            "SELECT owner_user_id FROM vendors WHERE id=:vid"
        ),args).scalar_one_or_none()
        if hint is None:
            raise HTTPException(404,"Vendor not found")
        args["uid"]=hint
        from backend.auth.auth_user_lock import acquire_user_locks
        acquire_user_locks(conn, (principal.user_id, hint))
        # Acquire both revision gates in ascending identity order.
        for uid in sorted({principal.user_id,hint}):
            rev=conn.execute(text(
                "SELECT authorization_revision FROM auth_user_revisions "
                "WHERE user_id=:uid FOR UPDATE"),{"uid":uid}).scalar_one_or_none()
            if rev is None:
                raise HTTPException(409,"Missing authorization revision")
        args["actor"]=require_vendor_actor(conn,principal)
        owner=conn.execute(text(
            "SELECT status FROM users WHERE id=:uid FOR UPDATE"
        ),args).scalar_one_or_none()
        roles=conn.execute(text(
            "SELECT r.code FROM user_roles ur JOIN roles r "
            "ON r.id=ur.role_id WHERE ur.user_id=:uid"
        ),args).scalars().all()
        vendor=conn.execute(text(
            "SELECT owner_user_id,status FROM vendors WHERE id=:vid FOR UPDATE"
        ),args).mappings().first()
        if (vendor is None or vendor["owner_user_id"]!=hint
            or vendor["status"]!="PENDING" or owner!="PENDING"
            or tuple(roles)!=("VENDOR",)):
            raise HTTPException(409,"Vendor approval conflict")
        for sql in (
            "UPDATE users SET status='ACTIVE' WHERE id=:uid AND status='PENDING'",
            "UPDATE vendors SET status='APPROVED' WHERE id=:vid AND status='PENDING'",
            "UPDATE auth_user_revisions SET authorization_revision="
            "authorization_revision+1 WHERE user_id=:uid",
            "INSERT INTO vendor_status_history(vendor_id,previous_status,new_status,reason,actor_user_id) VALUES(:vid,'PENDING','APPROVED','Admin approval',:actor)",
            "INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id) "
            "VALUES(:actor,'VENDOR_APPROVED','VENDOR',:vid)",
        ):
            if conn.execute(text(sql),args).rowcount!=1:
                raise RuntimeError("Vendor approval write conflict")
    return {"id":str(vendor_id),"status":"APPROVED"}

@router.get('/{vendor_id}/profile')
def vendor_profile(vendor_id: int, principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value not in ('ADMIN','SUPER_ADMIN'):
        raise HTTPException(403,'Vendor profile denied')
    if not 1 <= vendor_id <= (1<<64)-1:
        raise HTTPException(422,'Invalid vendor ID')
    with development_engine().execution_options(isolation_level='READ COMMITTED').begin() as conn:
        require_vendor_actor(conn,principal)
        row=conn.execute(text('SELECT v.id,v.public_id,v.business_name,v.registration_number,v.status,u.full_name,u.email,u.phone FROM vendors v JOIN users u ON u.id=v.owner_user_id WHERE v.id=:vid'),{'vid':vendor_id}).mappings().one_or_none()
        if row is None: raise HTTPException(404,'Vendor not found')
        return {**dict(row),'id':str(row['id'])}

self_router = APIRouter(prefix='/api/vendor/me', tags=['Vendor self profile'])
@self_router.get('/profile')
def own_vendor_profile(response: Response, principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value != 'VENDOR': raise HTTPException(403,'Vendor access denied')
    with development_engine().connect() as conn:
        rows=conn.execute(text("SELECT v.id,v.public_id,v.business_name,v.registration_number,v.status,u.full_name,u.email,u.phone FROM vendors v JOIN users u ON u.id=v.owner_user_id WHERE v.owner_user_id=:uid AND v.status='APPROVED' AND u.status='ACTIVE' AND u.deleted_at IS NULL LIMIT 2"),{'uid':principal.user_id}).mappings().all()
        if len(rows)!=1: raise HTTPException(403,'Vendor access denied')
        row=rows[0]
        response.headers['Cache-Control']='no-store'
        return {**dict(row),'id':str(row['id'])}

@self_router.get('/dashboard')
def own_dashboard(response: Response, principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value != 'VENDOR': raise HTTPException(403,'Vendor access denied')
    with development_engine().connect() as conn:
        rows=conn.execute(text("SELECT v.id, (SELECT COUNT(*) FROM tasks t WHERE t.vendor_id=v.id AND t.task_type='GAS_FILLING') AS gas_tasks, (SELECT COUNT(*) FROM tasks t WHERE t.vendor_id=v.id AND t.task_type='SERVICE') AS service_tasks FROM vendors v JOIN users u ON u.id=v.owner_user_id WHERE v.owner_user_id=:uid AND v.status='APPROVED' AND u.status='ACTIVE' AND u.deleted_at IS NULL LIMIT 2"),{'uid':principal.user_id}).mappings().all()
        if len(rows)!=1: raise HTTPException(403,'Vendor access denied')
        row=rows[0];response.headers['Cache-Control']='no-store'
        return {'vendor_id':str(row['id']),'gas_tasks':int(row['gas_tasks']),'service_tasks':int(row['service_tasks'])}
