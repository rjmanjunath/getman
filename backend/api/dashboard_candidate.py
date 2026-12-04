"""GETMAN protected dashboard API candidate.

Isolated FastAPI router.
No application registration, database access,
authentication bypass, persistence or task execution.
"""

from typing import Protocol

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from services.device_dashboard_query_candidate import (
    DashboardQuery,
    MAX_PAGE_SIZE,
)


class DashboardPrincipal(Protocol):
    """Principal supplied by a future authentication provider."""

    subject: str


class DashboardQueryExecutor(Protocol):
    """Authorized dashboard query execution contract."""

    def execute(
        self,
        query: DashboardQuery,
        *,
        principal: DashboardPrincipal,
    ) -> dict:
        ...


def require_dashboard_principal() -> DashboardPrincipal:
    """Fail closed until real authentication is configured."""

    raise HTTPException(
        status_code=503,
        detail="Dashboard authorization provider is not configured",
    )


def get_dashboard_query_executor() -> DashboardQueryExecutor:
    """Fail closed until repository integration is configured."""

    raise HTTPException(
        status_code=503,
        detail="Dashboard query service is not configured",
    )


router = APIRouter(tags=["protected-dashboard"])


@router.get("/api/dashboard")
def get_dashboard(
    search: str = Query(default="", max_length=45),
    connectivity: list[str] | None = Query(default=None),
    classification: list[str] | None = Query(default=None),
    freshness: list[str] | None = Query(default=None),
    tank_level_status: list[str] | None = Query(default=None),
    line_pressure_status: list[str] | None = Query(default=None),
    operation_status: list[str] | None = Query(default=None),
    current_gas_alarm: list[str] | None = Query(default=None),
    latched_gas_alarm: list[str] | None = Query(default=None),
    power_status: list[str] | None = Query(default=None),
    system_status: list[str] | None = Query(default=None),
    telemetry_record_available: list[bool] | None = Query(default=None),
    configuration_available: list[bool] | None = Query(default=None),
    sort_by: str = Query(default="device_id"),
    sort_direction: str = Query(default="ASC"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    principal: DashboardPrincipal = Depends(
        require_dashboard_principal
    ),
    executor: DashboardQueryExecutor = Depends(
        get_dashboard_query_executor
    ),
) -> dict:
    """Return an authorized, filtered dashboard response."""

    filters = {
        name: values
        for name, values in {
            "connectivity": connectivity,
            "classification": classification,
            "freshness": freshness,
            "tank_level_status": tank_level_status,
            "line_pressure_status": line_pressure_status,
            "operation_status": operation_status,
            "current_gas_alarm": current_gas_alarm,
            "latched_gas_alarm": latched_gas_alarm,
            "power_status": power_status,
            "system_status": system_status,
            "telemetry_record_available": telemetry_record_available,
            "configuration_available": configuration_available,
        }.items()
        if values is not None
    }

    try:
        query = DashboardQuery(
            search=search,
            filters=filters,
            sort_by=sort_by,
            sort_direction=sort_direction,
            page=page,
            page_size=page_size,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from None

    return executor.execute(
        query,
        principal=principal,
    )
