import os

from fastapi import FastAPI

from backend.config import get_settings

local_account_runtime = (
    os.environ.get("WSL_DISTRO_NAME") == "GETMAN-Ubuntu"
    and get_settings().app_env == "development"
)

app = FastAPI(
    title="GETMAN V1",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url=None,
)

if local_account_runtime:
    from backend.account_management.business_monitoring_router_v2 import (
        router as business_monitoring_router,
    )

    app.include_router(business_monitoring_router)
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "application": "GETMAN V1",
        "version": "0.1.0",
    }

# Isolated development database readiness
from fastapi import HTTPException
from sqlalchemy import text
from backend.database import create_database_engine
from backend.database_runtime import runtime_database_contract
from functools import lru_cache

@lru_cache(maxsize=1)
def development_engine():
    return create_database_engine()

@app.get("/api/health/db")
def database_health():
    try:
        contract = runtime_database_contract()
        with development_engine().connect() as conn:
            db, user = conn.execute(
                text("SELECT DATABASE(), CURRENT_USER()")
            ).one()
            if db != contract["database"] or user != contract["account"]:
                raise RuntimeError("Unexpected database identity")
            count = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_TYPE='BASE TABLE'"
            )).scalar_one()
            if count != contract["tables"]:
                raise RuntimeError("Unexpected permanent schema")
        return {
            "status": "ok",
            "database": db,
            "tables": count,
            "environment": contract["environment"]
        }
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Permanent database unavailable"
        ) from None


from backend.api.auth_login import router as login_router
from backend.api.auth_identity import router as identity_router

app.include_router(login_router)
app.include_router(identity_router)


from backend.api.auth_session import router as session_router
app.include_router(session_router)


from backend.api.admin_vendors import router as admin_vendor_router

from backend.api.admin_workers import router as worker_router
if not local_account_runtime:
    app.include_router(admin_vendor_router)
    app.include_router(worker_router)

from backend.api.admin_devices import router as device_router
app.include_router(device_router)

from backend.api.admin_auctions import router as auction_router
app.include_router(auction_router)

from backend.api.admin_auctions import vendor_router as vendor_auction_router
app.include_router(vendor_auction_router)

from backend.api.driver_tasks import router as driver_router
app.include_router(driver_router)

from backend.api.monitoring_v3_candidate import router as monitoring_router
app.include_router(monitoring_router)


# GETMAN ACCOUNT MANAGEMENT REGISTRATION
from backend.account_management.account_runtime_registration import (
    build_runtime_account_router,
)

if local_account_runtime:
    from backend.account_management.account_connections_v2 import (
        creation_connection_factory,
        lifecycle_connection_factory,
    )
    from backend.account_management.account_runtime_registration_v2 import (
        build_runtime_account_router_v2,
    )
    from backend.account_management.lifecycle_runtime_registration_v2 import (
        build_runtime_lifecycle_router_v2,
    )
    from backend.account_management.monitoring_runtime_registration_v2 import (
        build_runtime_monitoring_router_v2,
    )

    app.include_router(build_runtime_monitoring_router_v2())
    app.include_router(build_runtime_account_router_v2(
        connection_factory=creation_connection_factory,
    ))
    app.include_router(build_runtime_lifecycle_router_v2(
        connection_factory=lifecycle_connection_factory,
    ))
else:
    app.include_router(build_runtime_account_router())


# FAST31 Vendor read integration
from backend.api.vendor_read_api import router as vendor_read_router
from backend.api.admin_vendor_profile import router as admin_vendor_profile_router

if not local_account_runtime:
    app.include_router(vendor_read_router)
    app.include_router(admin_vendor_profile_router)
