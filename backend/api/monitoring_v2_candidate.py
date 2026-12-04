"""Unregistered router. Dependencies fail closed until configured."""
from fastapi import APIRouter, Depends, HTTPException, Response
from backend.api.auth_identity import current_principal
from backend.dashboard_subadmin_scope_candidate import role_of, ScopeDenied
from backend.dashboard_scoped_reads_candidate import read_scoped
router=APIRouter()

def monitoring_provider():
    raise HTTPException(503,"Telemetry unavailable",headers={"Cache-Control":"no-store"})

def authorized_principal(principal=Depends(current_principal)):
    try: role_of(principal)
    except ScopeDenied: raise HTTPException(403,"Monitoring denied",headers={"Cache-Control":"no-store"}) from None
    return principal

@router.get("/api/monitoring/devices")
def devices(response:Response, principal=Depends(authorized_principal), provider=Depends(monitoring_provider)):
    from backend.main import development_engine
    repository, permission_code=provider
    try:
        snapshots=read_scoped(principal,development_engine(),repository,permission_code=permission_code)
        result=[{"device_id":s.identity.device_id,"telemetry_available":s.telemetry is not None,"connectivity":"UNKNOWN"} for s in snapshots]
    except ScopeDenied: raise HTTPException(403,"Monitoring denied",headers={"Cache-Control":"no-store"}) from None
    except Exception: raise HTTPException(503,"Telemetry unavailable",headers={"Cache-Control":"no-store"}) from None
    response.headers["Cache-Control"]="no-store"
    return {"devices":result}

