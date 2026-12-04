"""Reference device status evaluation.

Pure computation. No database or network access.
Not a certified industrial safety controller.
"""

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from enum import StrEnum

from backend.integrations.data_logger.models import DeviceSnapshot
from services.telemetry_processor import (
    ProcessedTelemetry,
    ReadingQuality,
    process_telemetry,
)


class Classification(StrEnum):
    NORMAL = "NORMAL"
    LOW = "LOW"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


class AlarmStatus(StrEnum):
    SAFE = "SAFE"
    ALERT = "ALERT"
    ISSUE = "ISSUE"
    UNKNOWN = "UNKNOWN"


class HealthStatus(StrEnum):
    OK = "OK"
    FAULT = "FAULT"
    UNKNOWN = "UNKNOWN"


class Connectivity(StrEnum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class DeviceStatus:
    device_id: str
    telemetry: ProcessedTelemetry | None
    last_log_time: datetime | None
    evaluated_at: datetime
    connectivity: Connectivity
    classification: Classification
    tank_level_status: AlarmStatus
    gas_alarm_status: AlarmStatus
    line_pressure_status: AlarmStatus
    operation_status: AlarmStatus
    power_status: HealthStatus
    system_status: HealthStatus


def aware(timestamp):
    return (
        timestamp is not None
        and timestamp.tzinfo is not None
        and timestamp.utcoffset() is not None
    )


def valid_threshold(value):
    return (
        value is not None
        and value.is_finite()
        and value > 0
    )


def connectivity_status(log_time, interval, now):
    if not aware(now):
        raise ValueError("Evaluation time must be timezone-aware")

    if not aware(log_time):
        return Connectivity.UNKNOWN

    if interval is None or interval <= 0:
        return Connectivity.UNKNOWN

    age = (
        now.astimezone(timezone.utc)
        - log_time.astimezone(timezone.utc)
    )

    if age < timedelta(0):
        return Connectivity.UNKNOWN

    if age.total_seconds() > interval * 4:
        return Connectivity.OFFLINE

    return Connectivity.ONLINE


def lower_limit_alarm(reading, threshold):
    if reading.quality != ReadingQuality.VALID:
        return AlarmStatus.UNKNOWN

    if not valid_threshold(threshold):
        return AlarmStatus.UNKNOWN

    scaled = reading.raw_value * Decimal("1000")

    if scaled < threshold:
        return AlarmStatus.ISSUE

    if scaled < threshold * 2:
        return AlarmStatus.ALERT

    return AlarmStatus.SAFE


def detector_alarm(reading, threshold):
    raw = reading.raw_value

    if raw is None or not raw.is_finite():
        return AlarmStatus.UNKNOWN

    # Preserve high-signal warning even when the reading
    # exceeds the reference conversion range.
    if raw > Decimal("20"):
        return AlarmStatus.ISSUE

    if reading.quality != ReadingQuality.VALID:
        return AlarmStatus.UNKNOWN

    if valid_threshold(threshold):
        if raw * Decimal("1000") >= threshold:
            return AlarmStatus.ISSUE

    if not valid_threshold(threshold):
        return AlarmStatus.UNKNOWN

    normalized = (
        (raw - Decimal("4"))
        / Decimal("16")
        * Decimal("100")
    )

    if normalized >= Decimal("15"):
        return AlarmStatus.ALERT

    return AlarmStatus.SAFE


def combine_alarms(*statuses):
    if AlarmStatus.ISSUE in statuses:
        return AlarmStatus.ISSUE

    if AlarmStatus.UNKNOWN in statuses:
        return AlarmStatus.UNKNOWN

    if AlarmStatus.ALERT in statuses:
        return AlarmStatus.ALERT

    return AlarmStatus.SAFE


def evaluate_device(snapshot: DeviceSnapshot, *, now: datetime):
    if not aware(now):
        raise ValueError("Evaluation time must be timezone-aware")

    now = now.astimezone(timezone.utc)

    raw = snapshot.telemetry
    limits = snapshot.thresholds

    # Defensive check even if model validation was bypassed.
    for item in (raw, limits):
        if item is not None:
            if item.device_id != snapshot.identity.device_id:
                raise ValueError("Device identity mismatch")

    converted = process_telemetry(raw) if raw else None

    log_time = raw.log_time if raw else None
    interval = limits.http_post_interval if limits else None

    connection = connectivity_status(
        log_time, interval, now
    )

    tank = AlarmStatus.UNKNOWN
    detector = AlarmStatus.UNKNOWN
    line = AlarmStatus.UNKNOWN
    power = HealthStatus.UNKNOWN

    if connection == Connectivity.ONLINE and converted:
        tank = lower_limit_alarm(
            converted.gas_percentage,
            limits.ang3_lower_limit,
        )

        line = lower_limit_alarm(
            converted.line_pressure_bar,
            limits.ang5_lower_limit,
        )

        detector = detector_alarm(
            converted.gas_detector_percentage,
            limits.ang2_lower_limit,
        )

        if (
            raw.power_level is not None
            and raw.power_level >= 0
            and valid_threshold(limits.ang6_lower_limit)
        ):
            power = (
                HealthStatus.FAULT
                if Decimal(raw.power_level) * 1000
                < limits.ang6_lower_limit
                else HealthStatus.OK
            )

    classification = {
        AlarmStatus.SAFE: Classification.NORMAL,
        AlarmStatus.ALERT: Classification.LOW,
        AlarmStatus.ISSUE: Classification.CRITICAL,
        AlarmStatus.UNKNOWN: Classification.UNKNOWN,
    }[tank]

    if (
        connection == Connectivity.OFFLINE
        or power == HealthStatus.FAULT
    ):
        system = HealthStatus.FAULT

    elif (
        connection == Connectivity.ONLINE
        and power == HealthStatus.OK
    ):
        system = HealthStatus.OK

    else:
        system = HealthStatus.UNKNOWN

    return DeviceStatus(
        device_id=snapshot.identity.device_id,
        telemetry=converted,
        last_log_time=log_time,
        evaluated_at=now,
        connectivity=connection,
        classification=classification,
        tank_level_status=tank,
        gas_alarm_status=detector,
        line_pressure_status=line,
        operation_status=combine_alarms(tank, line),
        power_status=power,
        system_status=system,
    )
