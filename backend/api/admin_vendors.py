from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from backend.api.auth_identity import current_principal
from backend.api.admin_guard import require_locked_admin
from backend.auth.passwords_candidate import hash_password, validate_new_password
from backend.auth.user_lock_initialization import initialize_user_lock

router = APIRouter(prefix="/api/admin/vendors", tags=["Vendors"])

class VendorRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    username: str = Field(min_length=3,max_length=100)
    email: str = Field(min_length=5,max_length=255)
    password: str = Field(repr=False)
    full_name: str = Field(min_length=1,max_length=200)
    business_name: str = Field(min_length=1,max_length=255)
    registration_number: str | None = Field(default=None,max_length=100)

    @field_validator("username", "email", "full_name", "business_name", "registration_number", mode="before")
    @classmethod
    def trim_profile(cls, value):
        return value.strip() if isinstance(value, str) else value

@router.post("",status_code=201)
def register(body: VendorRegistration, principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value != "ADMIN":
        raise HTTPException(403,"Administrator required")
    try:
        validate_new_password(body.password)
    except ValueError:
        raise HTTPException(422,"Invalid password") from None
    args = body.model_dump(exclude={"password"})
    args["password_hash"] = hash_password(body.password)
    engine = development_engine().execution_options(isolation_level="READ COMMITTED")
    try:
        with engine.begin() as conn:
            args["actor"] = require_locked_admin(conn,principal)
            args["uid"] = conn.execute(text(
                "INSERT INTO users(username,email,password_hash,full_name,status) "
                "VALUES(:username,:email,:password_hash,:full_name,'PENDING')"
                ),args).lastrowid
            conn.execute(text("INSERT INTO user_roles(user_id,role_id) "
                "VALUES(:uid,(SELECT id FROM roles WHERE code='VENDOR'))"),args)
            conn.execute(text("INSERT INTO auth_user_revisions(user_id) VALUES(:uid)"),args)
            initialize_user_lock(conn, args["uid"])
            args["vid"] = conn.execute(text(
                "INSERT INTO vendors(owner_user_id,business_name,registration_number) "
                "VALUES(:uid,:business_name,:registration_number)"),args).lastrowid
            day = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d")
            args["ref"] = f"VENDOR-{day}-{args['vid']:06d}"
            conn.execute(text("UPDATE vendors SET public_id=:ref WHERE id=:vid"),args)
            conn.execute(text("INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id) "
                "VALUES(:actor,'VENDOR_REGISTERED','VENDOR',:vid)"),args)
    except IntegrityError:
        raise HTTPException(409,"Registration conflict")
    return {"id":args["vid"],"public_id":args["ref"],"status":"PENDING"}


@router.get("")
def list_vendors(principal=Depends(current_principal)):
    from backend.main import development_engine
    engine = development_engine().execution_options(isolation_level="READ COMMITTED")
    with engine.begin() as conn:
        require_locked_admin(conn,principal)
        rows = conn.execute(text(
            "SELECT id,public_id,owner_user_id,business_name,"
            "registration_number,status,created_at "
            "FROM vendors ORDER BY id DESC LIMIT 100"
        )).mappings().all()
        return {"vendors":[dict(row) for row in rows]}

@router.post("/{vendor_id}/approve")
def approve_vendor(vendor_id: int, principal=Depends(current_principal)):
    from backend.main import development_engine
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
        # Acquire both revision gates in ascending identity order.
        for uid in sorted({principal.user_id,hint}):
            rev=conn.execute(text(
                "SELECT authorization_revision FROM auth_user_revisions "
                "WHERE user_id=:uid FOR UPDATE"),{"uid":uid}).scalar_one_or_none()
            if rev is None:
                raise HTTPException(409,"Missing authorization revision")
        args["actor"]=require_locked_admin(conn,principal)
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
            "INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id) "
            "VALUES(:actor,'VENDOR_APPROVED','VENDOR',:vid)",
        ):
            if conn.execute(text(sql),args).rowcount!=1:
                raise RuntimeError("Vendor approval write conflict")
    return {"id":vendor_id,"status":"APPROVED"}
