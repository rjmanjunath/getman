from datetime import datetime, timezone, timedelta

import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    RawTelemetry,
    DeviceThresholds,
    DeviceSnapshot,
)

from services.device_status import (
    evaluate_device,
    AlarmStatus,
    Classification,
    Connectivity,
    HealthStatus,
)


NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def evaluate(raw_changes=None, limit_changes=None):
    raw = {
        "device_id": "TEST-001",
        "gas_level": "3",
        "gas_detector": "4",
        "tank_pressure": "3",
        "line_pressure": "2",
        "power_level": 2,
        "log_time": NOW,
    }

    limits = {
        "device_id": "TEST-001",
        "ang2_lower_limit": "8000",
        "ang3_lower_limit": "1000",
        "ang5_lower_limit": "500",
        "ang6_lower_limit": "1000",
        "http_post_interval": 30,
    }

    raw.update(raw_changes or {})
    limits.update(limit_changes or {})

    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(device_id="TEST-001"),
        telemetry=RawTelemetry(**raw),
        thresholds=DeviceThresholds(**limits),
    )

    return evaluate_device(snapshot, now=NOW)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("0", Classification.CRITICAL),
        ("0.999", Classification.CRITICAL),
        ("1", Classification.LOW),
        ("1.999", Classification.LOW),
        ("2", Classification.NORMAL),
        ("5", Classification.NORMAL),
        (None, Classification.UNKNOWN),
        ("-1", Classification.UNKNOWN),
        ("6", Classification.UNKNOWN),
    ],
)
def test_gas_classification(raw, expected):
    assert evaluate(
        {"gas_level": raw}
    ).classification == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("4", AlarmStatus.SAFE),
        ("6.399", AlarmStatus.SAFE),
        ("6.4", AlarmStatus.ALERT),
        ("7.999", AlarmStatus.ALERT),
        ("8", AlarmStatus.ISSUE),
        ("20", AlarmStatus.ISSUE),
        ("21", AlarmStatus.ISSUE),
        ("3", AlarmStatus.UNKNOWN),
        (None, AlarmStatus.UNKNOWN),
    ],
)
def test_detector_alarm(raw, expected):
    assert evaluate(
        {"gas_detector": raw}
    ).gas_alarm_status == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("0.499", AlarmStatus.ISSUE),
        ("0.5", AlarmStatus.ALERT),
        ("0.999", AlarmStatus.ALERT),
        ("1", AlarmStatus.SAFE),
        (None, AlarmStatus.UNKNOWN),
        ("6", AlarmStatus.UNKNOWN),
    ],
)
def test_line_pressure(raw, expected):
    assert evaluate(
        {"line_pressure": raw}
    ).line_pressure_status == expected


@pytest.mark.parametrize(
    "age, expected",
    [
        (0, Connectivity.ONLINE),
        (119, Connectivity.ONLINE),
        (120, Connectivity.ONLINE),
        (121, Connectivity.OFFLINE),
        (-1, Connectivity.UNKNOWN),
    ],
)
def test_connectivity(age, expected):
    result = evaluate({
        "log_time": NOW - timedelta(seconds=age)
    })

    assert result.connectivity == expected


@pytest.mark.parametrize("interval", [None, 0, -1])
def test_invalid_interval(interval):
    result = evaluate(
        limit_changes={"http_post_interval": interval}
    )

    assert result.connectivity == Connectivity.UNKNOWN
    assert result.classification == Classification.UNKNOWN


@pytest.mark.parametrize(
    "timestamp",
    [None, datetime(2026, 1, 1, 12, 0)],
)
def test_unknown_timestamp(timestamp):
    result = evaluate({"log_time": timestamp})
    assert result.connectivity == Connectivity.UNKNOWN


@pytest.mark.parametrize("threshold", [None, 0, -1])
def test_invalid_gas_threshold(threshold):
    result = evaluate(
        limit_changes={"ang3_lower_limit": threshold}
    )

    assert result.classification == Classification.UNKNOWN
    assert result.operation_status == AlarmStatus.UNKNOWN


@pytest.mark.parametrize(
    "power, expected",
    [
        (0, HealthStatus.FAULT),
        (1, HealthStatus.OK),
        (2, HealthStatus.OK),
        (-1, HealthStatus.UNKNOWN),
        (None, HealthStatus.UNKNOWN),
    ],
)
def test_power_status(power, expected):
    assert evaluate(
        {"power_level": power}
    ).power_status == expected


def test_offline_status():
    result = evaluate({
        "log_time": NOW - timedelta(seconds=121)
    })

    assert result.connectivity == Connectivity.OFFLINE
    assert result.system_status == HealthStatus.FAULT
    assert result.classification == Classification.UNKNOWN
    assert result.gas_alarm_status == AlarmStatus.UNKNOWN
    assert result.telemetry is not None


def test_operation_issue_precedence():
    result = evaluate({
        "gas_level": "0.5",
        "line_pressure": None,
    })

    assert result.operation_status == AlarmStatus.ISSUE


def test_operation_unknown_precedence():
    result = evaluate({
        "gas_level": "1.5",
        "line_pressure": None,
    })

    assert result.operation_status == AlarmStatus.UNKNOWN


def test_missing_detector_threshold():
    result = evaluate(
        limit_changes={"ang2_lower_limit": None}
    )

    assert result.gas_alarm_status == AlarmStatus.UNKNOWN


def test_missing_telemetry():
    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(device_id="TEST-001")
    )

    result = evaluate_device(snapshot, now=NOW)

    assert result.telemetry is None
    assert result.connectivity == Connectivity.UNKNOWN
    assert result.system_status == HealthStatus.UNKNOWN


def test_missing_thresholds():
    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(device_id="TEST-001"),
        telemetry=RawTelemetry(
            device_id="TEST-001",
            gas_level="3",
            log_time=NOW,
        ),
    )

    result = evaluate_device(snapshot, now=NOW)

    assert result.classification == Classification.UNKNOWN
    assert result.connectivity == Connectivity.UNKNOWN


def test_naive_evaluation_time_rejected():
    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(device_id="TEST-001")
    )

    with pytest.raises(ValueError):
        evaluate_device(
            snapshot,
            now=NOW.replace(tzinfo=None),
        )


def test_healthy_reference_snapshot():
    result = evaluate()

    assert result.classification == Classification.NORMAL
    assert result.gas_alarm_status == AlarmStatus.SAFE
    assert result.operation_status == AlarmStatus.SAFE
    assert result.power_status == HealthStatus.OK
    assert result.system_status == HealthStatus.OK
    assert result.connectivity == Connectivity.ONLINE
