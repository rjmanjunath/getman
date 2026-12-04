from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import text
from backend.api.auth_identity import current_principal
from backend.api.admin_guard import require_locked_admin

router = APIRouter(
    prefix="/api/admin/vendors",
    tags=["Vendors"]
)

@router.get("/{vendor_id}/profile")
def profile(vendor_id: int, response: Response,
            principal=Depends(current_principal)):
    from backend.main import development_engine

    if not 1 <= vendor_id <= (1 << 64)-1:
        raise HTTPException(422, "Invalid vendor ID")

    response.headers["Cache-Control"] = "no-store"

    with development_engine().begin() as conn:
        require_locked_admin(conn, principal)

        row = conn.execute(text(
            "SELECT v.id,v.public_id,v.business_name,"
            "v.registration_number,v.status,"
            "u.full_name,u.email,u.phone "
            "FROM vendors v JOIN users u "
            "ON u.id=v.owner_user_id "
            "WHERE v.id=:vid"
        ), {"vid": vendor_id}).mappings().one_or_none()

        if row is None:
            raise HTTPException(404, "Vendor not found")

        return dict(row)
