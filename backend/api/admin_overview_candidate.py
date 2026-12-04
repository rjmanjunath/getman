"""Candidate router: deliberately not registered in production main."""
from fastapi import APIRouter, Depends, HTTPException, Response
from backend.api.auth_identity import current_principal
from backend.dashboard_monitoring_scope_candidate import require_monitoring
from backend.dashboard_metrics_candidate import read_metrics

router = APIRouter()

@router.get("/api/admin/overview")
def overview(response: Response, principal=Depends(current_principal)):
    require_monitoring(principal)
    from backend.main import development_engine
    try:
        data = read_metrics(development_engine())
    except Exception:
        raise HTTPException(503, "Operational metrics unavailable", headers={"Cache-Control":"no-store"}) from None
    response.headers["Cache-Control"] = "no-store"
    return {"operations": data, "telemetry": None}

