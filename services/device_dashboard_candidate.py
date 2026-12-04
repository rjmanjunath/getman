"""GETMAN dashboard aggregation candidate.

Aggregates supplied, already-authorized monitoring results.
No database, network, persistence or task execution.
Counts describe the supplied population, not global totals.
"""

from datetime import datetime, timezone
from collections.abc import Iterable

from services.device_status import (
    Connectivity, Classification, AlarmStatus, HealthStatus,
)
from services.device_monitoring_candidate import (
    DeviceMonitoringResult, TelemetryFreshness,
)
from services.device_monitoring_response_candidate import (
    build_monitoring_response,
)

DASHBOARD_VERSION = "1.0"

_COUNT_FIELDS = (
    ("connectivity", Connectivity),
    ("classification", Classification),
    ("freshness", TelemetryFreshness),
    ("tank_level_status", AlarmStatus),
    ("line_pressure_status", AlarmStatus),
    ("operation_status", AlarmStatus),
    ("current_gas_alarm", AlarmStatus),
    ("latched_gas_alarm", AlarmStatus),
    ("power_status", HealthStatus),
    ("system_status", HealthStatus),
)


def _evaluation_time(value: datetime) -> str:
    if not isinstance(value, datetime):
        raise TypeError("Datetime required")
    if value.utcoffset() is None:
        raise ValueError("Aware evaluation timestamp required")
    return value.astimezone(timezone.utc).isoformat().replace(
        "+00:00", "Z")

def _validated_response(result, evaluated_at, seen):
    if not isinstance(result, DeviceMonitoringResult):
        raise TypeError("DeviceMonitoringResult required")

    response = build_monitoring_response(result)
    device_id = response["device_id"]

    if not isinstance(device_id, str) or not device_id.strip():
        raise ValueError("Invalid device identity")
    if device_id in seen:
        raise ValueError("Duplicate device identity")
    if response["evaluated_at"] != evaluated_at:
        raise ValueError("Evaluation timestamp mismatch")

    for field, enum_type in _COUNT_FIELDS:
        if response[field] not in {member.value for member in enum_type}:
            raise ValueError(f"Invalid dashboard category: {field}")

    for field in ("telemetry_record_available", "configuration_available"):
        if type(response[field]) is not bool:
            raise ValueError(f"Invalid availability flag: {field}")

    seen.add(device_id)
    return response


def _empty_summary() -> dict:
    summary = {"total_devices": 0}

    for field, enum_type in _COUNT_FIELDS:
        summary[field] = {
            member.value: 0 for member in enum_type
        }

    summary["telemetry_records"] = {
        "available": 0, "missing": 0,
    }
    summary["configuration_records"] = {
        "available": 0, "missing": 0,
    }
    return summary

def _count_response(summary: dict, response: dict) -> None:
    summary["total_devices"] += 1

    for field, _ in _COUNT_FIELDS:
        summary[field][response[field]] += 1

    for field, flag in (
        ("telemetry_records", "telemetry_record_available"),
        ("configuration_records", "configuration_available"),
    ):
        key = "available" if response[flag] else "missing"
        summary[field][key] += 1

def _verify_summary(summary: dict) -> None:
    total = summary["total_devices"]
    for field, _ in _COUNT_FIELDS:
        if sum(summary[field].values()) != total:
            raise ValueError(f"Dashboard count mismatch: {field}")
    for field in ("telemetry_records", "configuration_records"):
        if sum(summary[field].values()) != total:
            raise ValueError(f"Availability count mismatch: {field}")


def build_dashboard_response(
    results: Iterable[DeviceMonitoringResult],
    *,
    evaluated_at: datetime,
) -> dict:
    """Aggregate an already-authorized device population.

    Counts describe supplied results only.
    Device responses preserve input order.
    Empty populations are supported.
    """
    timestamp = _evaluation_time(evaluated_at)

    if isinstance(results, (str, bytes, dict)):
        raise TypeError("Monitoring result iterable required")
    if not isinstance(results, Iterable):
        raise TypeError("Monitoring result iterable required")

    summary = _empty_summary()
    seen = set()
    devices = []

    for result in results:
        response = _validated_response(result, timestamp, seen)
        _count_response(summary, response)
        devices.append(response)

    _verify_summary(summary)

    if len(devices) != summary["total_devices"]:
        raise ValueError("Dashboard device count mismatch")

    return {
        "dashboard_version": DASHBOARD_VERSION,
        "evaluated_at": timestamp,
        "population_scope": "SUPPLIED_DEVICES",
        "summary": summary,
        "devices": devices,
    }
