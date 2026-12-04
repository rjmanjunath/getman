"""GETMAN monitoring response candidate.

Explicit JSON-compatible field selection.
No database, network, persistence or task execution.
Authorization must be enforced by the calling layer.
"""

from datetime import datetime, timezone
from decimal import Decimal
from math import isfinite

from services.telemetry_processor import (
    ProcessedTelemetry,
    ReadingQuality,
    SensorReading,
)

from services.device_status import Connectivity

from services.device_monitoring_candidate import (
    DeviceMonitoringResult,
    TelemetryFreshness,
)


RESPONSE_VERSION = "1.0"


def _utc_timestamp(
    value: datetime | None,
) -> str | None:
    if value is None:
        return None

    if not isinstance(value, datetime):
        raise TypeError("Datetime required")

    if value.utcoffset() is None:
        raise ValueError("Aware timestamp required")

    return (
        value.astimezone(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _nonnegative_number(value) -> float:
    if isinstance(value, bool):
        raise ValueError("Numeric duration required")

    if not isinstance(value, (int, float)):
        raise ValueError("Numeric duration required")

    if not isfinite(value) or value < 0:
        raise ValueError("Invalid duration")

    return float(value)


def _reading_response(
    reading: SensorReading,
    *,
    unit: str,
) -> dict:
    if not isinstance(reading, SensorReading):
        raise TypeError("SensorReading required")

    if not isinstance(reading.quality, ReadingQuality):
        raise ValueError("Invalid reading quality")

    value = None

    if reading.quality == ReadingQuality.VALID:
        if not isinstance(reading.value, Decimal):
            raise ValueError("Valid Decimal required")

        if not reading.value.is_finite():
            raise ValueError("Nonfinite measurement")

        value = format(reading.value, "f")

    return {
        "value": value,
        "quality": reading.quality.value,
        "unit": unit,
    }


def _measurements_response(
    telemetry: ProcessedTelemetry | None,
) -> dict | None:
    if telemetry is None:
        return None

    if not isinstance(telemetry, ProcessedTelemetry):
        raise TypeError("ProcessedTelemetry required")

    return {
        "conversion_profile": telemetry.conversion_profile,
        "gas_percentage": _reading_response(
            telemetry.gas_percentage,
            unit="percent",
        ),
        "gas_detector_percentage": _reading_response(
            telemetry.gas_detector_percentage,
            unit="percent",
        ),
        "tank_pressure_bar": _reading_response(
            telemetry.tank_pressure_bar,
            unit="bar",
        ),
        "line_pressure_bar": _reading_response(
            telemetry.line_pressure_bar,
            unit="bar",
        ),
    }


def build_monitoring_response(
    result: DeviceMonitoringResult,
) -> dict:
    """Serialize one already-authorized monitoring result.

    Decimal measurements remain decimal strings.
    Invalid and missing measurements have null values.
    Last-known measurements are not persisted history.
    """

    if not isinstance(result, DeviceMonitoringResult):
        raise TypeError("DeviceMonitoringResult required")

    status = result.status
    state = result.state

    if (
        status.device_id != result.device_id
        or state.device_id != result.device_id
    ):
        raise ValueError("Device identity mismatch")

    if status.telemetry is not None:
        if status.telemetry.device_id != result.device_id:
            raise ValueError("Device identity mismatch")

    if status.evaluated_at != state.evaluated_at:
        raise ValueError("Evaluation timestamp mismatch")

    if status.connectivity != state.connectivity:
        raise ValueError("Connectivity mismatch")

    if not isinstance(result.freshness, TelemetryFreshness):
        raise ValueError("Invalid freshness")

    if result.freshness == TelemetryFreshness.CURRENT:
        if status.connectivity != Connectivity.ONLINE:
            raise ValueError("Current telemetry requires ONLINE")

        if (
            not result.telemetry_record_available
            or result.current_telemetry is None
            or result.sample_age_seconds is None
        ):
            raise ValueError("Current telemetry unavailable")

    if result.freshness == TelemetryFreshness.STALE:
        if status.connectivity != Connectivity.OFFLINE:
            raise ValueError("Stale telemetry requires OFFLINE")

    if result.freshness == TelemetryFreshness.MISSING:
        if (
            result.telemetry_record_available
            or status.telemetry is not None
            or result.sample_age_seconds is not None
        ):
            raise ValueError("Missing telemetry mismatch")

    evaluated_at = _utc_timestamp(status.evaluated_at)

    if evaluated_at is None:
        raise ValueError("Evaluation timestamp required")

    sample_age = None
    last_log_time = None

    if result.sample_age_seconds is not None:
        sample_age = _nonnegative_number(
            result.sample_age_seconds
        )

        last_log_time = _utc_timestamp(
            status.last_log_time
        )

        if last_log_time is None:
            raise ValueError("Sample timestamp required")

        actual_age = (
            status.evaluated_at - status.last_log_time
        ).total_seconds()

        if actual_age < 0 or actual_age != sample_age:
            raise ValueError("Sample age mismatch")

    return {
        "response_version": RESPONSE_VERSION,
        "device_id": result.device_id,
        "evaluated_at": evaluated_at,
        "last_log_time": last_log_time,
        "sample_age_seconds": sample_age,
        "freshness": result.freshness.value,
        "connectivity": status.connectivity.value,
        "classification": status.classification.value,
        "current_measurements": _measurements_response(
            result.current_telemetry
        ),
        "last_known_measurements": _measurements_response(
            result.last_known_telemetry
        ),
        "tank_level_status": status.tank_level_status.value,
        "line_pressure_status": status.line_pressure_status.value,
        "operation_status": status.operation_status.value,
        "power_status": status.power_status.value,
        "system_status": status.system_status.value,
        "current_gas_alarm": result.current_gas_alarm.value,
        "latched_gas_alarm": result.latched_gas_alarm.value,
        "high_level_duration_seconds": _nonnegative_number(
            result.high_level_duration_seconds
        ),
        "telemetry_record_available": (
            result.telemetry_record_available
        ),
        "configuration_available": (
            result.threshold_record_available
        ),
    }
