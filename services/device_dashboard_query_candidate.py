"""GETMAN advanced dashboard query candidate.

Offline processing of supplied, already-authorized devices.
No database, network, persistence or task execution.
"""

from dataclasses import dataclass
from datetime import datetime
from collections.abc import Iterable, Mapping
from types import MappingProxyType

from services.device_status import (
    Connectivity, Classification, AlarmStatus, HealthStatus,
)
from services.device_monitoring_candidate import (
    DeviceMonitoringResult, TelemetryFreshness,
)
from services.device_dashboard_candidate import (
    build_dashboard_response,
)

QUERY_VERSION = "1.0"
MAX_SEARCH_LENGTH = 45
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200

STATUS_FILTERS = MappingProxyType({
    "connectivity": Connectivity,
    "classification": Classification,
    "freshness": TelemetryFreshness,
    "tank_level_status": AlarmStatus,
    "line_pressure_status": AlarmStatus,
    "operation_status": AlarmStatus,
    "current_gas_alarm": AlarmStatus,
    "latched_gas_alarm": AlarmStatus,
    "power_status": HealthStatus,
    "system_status": HealthStatus,
})
AVAILABILITY_FILTERS = frozenset((
    "telemetry_record_available", "configuration_available",
))
SORT_FIELDS = frozenset((
    "device_id", "connectivity", "classification",
    "freshness", "last_log_time",
))
SORT_DIRECTIONS = frozenset(("ASC", "DESC"))



@dataclass(frozen=True, slots=True)
class DashboardQuery:
    """Validated immutable dashboard query configuration."""

    search: str = ""
    filters: Mapping | None = None
    sort_by: str = "device_id"
    sort_direction: str = "ASC"
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE

    def __post_init__(self) -> None:
        search = _validate_search(self.search)
        filters = _validate_filters(self.filters)

        _validate_sorting(
            self.sort_by, self.sort_direction,
        )
        _validate_pagination(
            self.page, self.page_size,
        )

        object.__setattr__(self, "search", search)
        object.__setattr__(self, "filters", filters)



def _validate_search(value: str) -> str:
    if type(value) is not str:
        raise TypeError("Search must be a string")
    if len(value) > MAX_SEARCH_LENGTH:
        raise ValueError("Search exceeds maximum length")
    return value.strip().casefold()


def _validate_filters(filters: Mapping | None) -> Mapping:
    if filters is None:
        return MappingProxyType({})
    if not isinstance(filters, Mapping):
        raise TypeError("Filters must be a mapping")

    normalized = {}
    for field, values in filters.items():
        if type(field) is not str:
            raise TypeError("Filter field must be a string")
        if field not in STATUS_FILTERS and field not in AVAILABILITY_FILTERS:
            raise ValueError(f"Unsupported filter field: {field}")
        if type(values) not in (list, tuple, set, frozenset):
            raise TypeError(f"Filter values must be a collection: {field}")
        if not values:
            raise ValueError(f"Empty filter values: {field}")
        if field in STATUS_FILTERS:
            allowed = {member.value for member in STATUS_FILTERS[field]}
            for value in values:
                if type(value) is not str or value not in allowed:
                    raise ValueError(f"Invalid status filter: {field}")
        else:
            if any(type(value) is not bool for value in values):
                raise ValueError(f"Invalid availability filter: {field}")
        normalized[field] = frozenset(values)

    return MappingProxyType(normalized)



def _validate_sorting(sort_by: str, direction: str) -> None:
    if type(sort_by) is not str:
        raise TypeError("Sort field must be a string")
    if sort_by not in SORT_FIELDS:
        raise ValueError("Unsupported sort field")

    if type(direction) is not str:
        raise TypeError("Sort direction must be a string")
    if direction not in SORT_DIRECTIONS:
        raise ValueError("Unsupported sort direction")


def _validate_pagination(page: int, page_size: int) -> None:
    if type(page) is not int:
        raise TypeError("Page must be an integer")
    if page < 1:
        raise ValueError("Page must be positive")

    if type(page_size) is not int:
        raise TypeError("Page size must be an integer")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError("Page size outside permitted range")


def _matches_query(device: Mapping, query: DashboardQuery) -> bool:
    device_id = device["device_id"]

    if query.search and query.search not in device_id.casefold():
        return False

    for field, accepted in query.filters.items():
        if device[field] not in accepted:
            return False

    return True


def _sort_devices(devices: list, query: DashboardQuery) -> list:
    field = query.sort_by
    reverse = query.sort_direction == "DESC"

    present = [
        device for device in devices
        if device[field] is not None
    ]
    missing = [
        device for device in devices
        if device[field] is None
    ]

    present.sort(
        key=lambda device: (
            device[field].casefold()
            if field == "device_id"
            else device[field]
        ),
        reverse=reverse,
    )

    return present + missing




def _summarize_filtered_devices(devices: list) -> dict:
    summary = {"total_devices": len(devices)}

    for field, enum_type in STATUS_FILTERS.items():
        summary[field] = {
            member.value: 0 for member in enum_type
        }

    summary["telemetry_records"] = {
        "available": 0, "missing": 0,
    }
    summary["configuration_records"] = {
        "available": 0, "missing": 0,
    }

    for device in devices:
        for field in STATUS_FILTERS:
            summary[field][device[field]] += 1

        for field, group in (
            ("telemetry_record_available", "telemetry_records"),
            ("configuration_available", "configuration_records"),
        ):
            key = "available" if device[field] else "missing"
            summary[group][key] += 1

    return summary


def build_dashboard_query_response(
    results: Iterable[DeviceMonitoringResult],
    query: DashboardQuery,
    *,
    evaluated_at: datetime,
) -> dict:
    """Search, filter, sort and paginate supplied authorized devices.

    Summary counts cover all matching devices, not just the current page.
    Device records contain only the requested page.
    """
    if not isinstance(query, DashboardQuery):
        raise TypeError("DashboardQuery required")

    base = build_dashboard_response(
        results, evaluated_at=evaluated_at,
    )

    filtered = [
        device for device in base["devices"]
        if _matches_query(device, query)
    ]

    ordered = _sort_devices(filtered, query)

    total = len(ordered)
    total_pages = (
        (total + query.page_size - 1) // query.page_size
    )

    start = (query.page - 1) * query.page_size
    page_devices = ordered[start:start + query.page_size]

    return {
        "query_version": QUERY_VERSION,
        "evaluated_at": base["evaluated_at"],
        "population_scope": "FILTERED_SUPPLIED_DEVICES",
        "search": query.search,
        "sort": {
            "field": query.sort_by,
            "direction": query.sort_direction,
        },
        "pagination": {
            "page": query.page,
            "page_size": query.page_size,
            "total_matching": total,
            "total_pages": total_pages,
            "returned": len(page_devices),
            "has_previous": query.page > 1,
            "has_next": query.page < total_pages,
        },
        "summary": _summarize_filtered_devices(filtered),
        "devices": page_devices,
    }
