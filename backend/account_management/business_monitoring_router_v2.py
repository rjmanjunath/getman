"""Local HTTP integration for the existing Admin and Vendor reads."""

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response

from backend.api.transaction_principal import transaction_principal
from backend.auth.session_binding import parse_session_binding
from backend.auth.session_source_runtime import authorize_bound_session

from . import business_monitoring_service_v2 as service
from .account_connections_v2 import lifecycle_connection_factory
from .account_monitor_service import read_account_page, read_scoped_account_page, read_vendor_options
from .account_monitor import monitor_parameters
from .account_status_v2 import STATUS_WRITABLE_ROLES, add_staff_status_options
from .account_source_bridge_v2 import build_account_source_authorizer
from .business_monitoring_authority_v2 import build_monitoring_authorizer
from .business_monitoring_transaction_v2 import execute_business_monitoring
from .monitoring_cursor_bridge_v2 import execute_monitoring_cursor_read


router = APIRouter()
authorize_actor = build_monitoring_authorizer(
    build_account_source_authorizer(
        parse_binding=parse_session_binding,
        authorize_bound_session=authorize_bound_session,
    )
)

ACCOUNT_READ_ROLES = {
    "SUPER_ADMIN": {"SUPER_ADMIN", "ADMIN", "SUBADMIN", "VENDOR", "DRIVER", "TECHNICIAN"},
    "ADMIN": {"SUBADMIN", "VENDOR", "DRIVER", "TECHNICIAN"},
    "SUBADMIN": {"VENDOR"},
    "VENDOR": {"DRIVER", "TECHNICIAN"},
}


def authorized_read(response, claims, role, operation):
    response.headers["Cache-Control"] = "no-store"
    try:
        return execute_business_monitoring(
            connection_factory=lifecycle_connection_factory,
            verified_claims=claims,
            required_role=role,
            authorize_actor=authorize_actor,
            operation=operation,
        )
    except PermissionError:
        raise HTTPException(403, "Monitoring authorization denied") from None


@router.get("/api/admin/vendors", tags=["Vendors"])
def list_vendors(response: Response, claims=Depends(transaction_principal)):
    return authorized_read(response, claims, "ADMIN", lambda cursor, actor: service.list_vendors())


@router.get("/api/admin/workers", tags=["Workers"])
def list_workers(response: Response, claims=Depends(transaction_principal)):
    return authorized_read(response, claims, "ADMIN", lambda cursor, actor: service.list_workers())


@router.get("/api/admin/vendors/{vendor_id}/profile", tags=["Vendors"], name="profile")
def admin_vendor_profile(
    response: Response,
    vendor_id: int = Path(ge=1, lt=2**64),
    claims=Depends(transaction_principal),
):
    result = authorized_read(
        response, claims, "ADMIN", lambda cursor, actor: service.admin_vendor_profile(vendor_id)
    )
    if result is None:
        raise HTTPException(404, "Vendor not found")
    return result


@router.get("/api/vendor/me/profile", tags=["Vendor"], name="profile")
def vendor_profile(response: Response, claims=Depends(transaction_principal)):
    return authorized_read(
        response, claims, "VENDOR",
        lambda cursor, actor: service.own_vendor_profile(actor.user_id, actor.vendor_id),
    )


@router.get("/api/vendor/me/dashboard", tags=["Vendor"])
def dashboard(response: Response, claims=Depends(transaction_principal)):
    return authorized_read(
        response, claims, "VENDOR",
        lambda cursor, actor: service.own_vendor_dashboard(actor.user_id, actor.vendor_id),
    )


@router.get("/api/v2/accounts/vendor-options", tags=["Account Management V2"])
def vendor_options(response: Response, claims=Depends(transaction_principal)):
    return authorized_read(
        response, claims, "SUPER_ADMIN",
        lambda cursor, actor: execute_monitoring_cursor_read(read_vendor_options),
    )


@router.get("/api/v2/accounts/VENDOR/{user_id}/profile", tags=["Account Management V2"])
def account_vendor_profile(
    response: Response,
    user_id: int = Path(ge=1, lt=2**64),
    claims=Depends(transaction_principal),
):
    def read(cursor, actor):
        cursor.execute("SELECT id FROM vendors WHERE owner_user_id=%s", (user_id,))
        rows = cursor.fetchall()
        return service.admin_vendor_profile(rows[0][0]) if len(rows) == 1 else None

    result = authorized_read(response, claims, "ADMIN", read)
    if result is None:
        raise HTTPException(404, "Vendor not found")
    return result


@router.get("/api/v2/accounts/{role}", tags=["Account Management V2"])
def monitor_accounts(
    role: str,
    response: Response,
    search: str = Query("", max_length=100),
    status: str = Query("", max_length=20),
    page: int = Query(1, ge=1, le=10000),
    claims=Depends(transaction_principal),
):
    target = role.upper()
    try:
        monitor_parameters(target, search, status, page)
    except ValueError:
        raise HTTPException(422, "Invalid account filters") from None

    actor_role = claims["role"]
    if target not in ACCOUNT_READ_ROLES.get(actor_role, ()):
        raise HTTPException(403, "Monitoring authorization denied")

    def read(cursor, actor):
        creator_id = (
            actor.user_id
            if actor.role in ("SUBADMIN", "VENDOR") or
            (actor.role == "ADMIN" and target == "SUBADMIN")
            else None
        )
        if creator_id is None:
            result = execute_monitoring_cursor_read(
                lambda monitoring_cursor: read_account_page(monitoring_cursor, target, search, status, page)
            )
            if actor.role == "SUPER_ADMIN" and target in STATUS_WRITABLE_ROLES:
                add_staff_status_options(cursor, result["items"])
            return result
        return read_scoped_account_page(
            cursor, target, search, status, page,
            creator_id=creator_id, vendor_id=actor.vendor_id,
        )

    return authorized_read(response, claims, actor_role, read)
