from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import text
from backend.api.auth_identity import current_principal
from .vendor_read_guard import require_locked_vendor

router = APIRouter(
    prefix="/api/vendor/me",
    tags=["Vendor"]
)

def own_vendor(conn, principal):
    uid = require_locked_vendor(conn, principal)

    rows = conn.execute(text(
        "SELECT id, public_id, owner_user_id, "
        "business_name, registration_number, status "
        "FROM vendors WHERE owner_user_id=:uid "
        "FOR UPDATE"
    ), {"uid": uid}).mappings().all()

    if len(rows) != 1 or rows[0]["status"] != "APPROVED":
        raise HTTPException(403, "Vendor unavailable")

    return dict(rows[0])

@router.get("/profile")
def profile(response: Response,
            principal=Depends(current_principal)):
    from backend.main import development_engine

    response.headers["Cache-Control"] = "no-store"

    with development_engine().begin() as conn:
        vendor = own_vendor(conn, principal)

        user = conn.execute(text(
            "SELECT full_name,email,phone FROM users "
            "WHERE id=:uid"
        ), {"uid": principal.user_id}).mappings().one()

        return {
            "public_id": vendor["public_id"],
            "business_name": vendor["business_name"],
            "registration_number": vendor["registration_number"],
            "status": vendor["status"],
            "full_name": user["full_name"],
            "email": user["email"],
            "phone": user["phone"]
        }


@router.get("/dashboard")
def dashboard(response: Response,
              principal=Depends(current_principal)):
    from backend.main import development_engine

    response.headers["Cache-Control"] = "no-store"

    with development_engine().begin() as conn:
        vendor = own_vendor(conn, principal)
        args = {"vid": vendor["id"], "kind": 'GAS_FILLING'}

        gas = conn.execute(
            text('SELECT COUNT(*) FROM tasks WHERE vendor_id=:vid AND `task_type`=:kind'), args
        ).scalar_one()

        service = conn.execute(text(
            "SELECT COUNT(*) FROM tasks "
            "WHERE vendor_id=:vid AND task_type='SERVICE'"
        ), args).scalar_one()

        return {
            "gas_tasks": int(gas),
            "service_tasks": int(service)
        }
