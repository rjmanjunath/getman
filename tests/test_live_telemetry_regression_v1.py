"""Offline regression derived from 2026-11-24 observations.

Synthetic device identifiers and evaluation timestamps.
Observed raw sensor values and configured thresholds.
No live database or network access required.
Reference formulas are not physical calibration evidence.
"""

from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    RawTelemetry,
    DeviceThresholds,
    DeviceSnapshot,
)

from services.telemetry_processor import (
    ReadingQuality,
    process_telemetry,
)

from services.device_status import (
    AlarmStatus,
    Classification,
    Connectivity,
    HealthStatus,
    evaluate_device,
)

from services.device_state import update_device_state


D = Decimal
NOW = datetime(2026, 11, 24, 12, 23, 22,
               tzinfo=timezone.utc)


def snapshot(
    device_id,
    gas,
    detector,
    tank,
    line,
    line_limit,
    age,
):
    return DeviceSnapshot(
        identity=DeviceIdentity(device_id=device_id),
        telemetry=RawTelemetry(
            device_id=device_id,
            gas_level=D(gas),
            gas_detector=D(detector),
            tank_pressure=D(tank),
            line_pressure=D(line),
            power_level=12,
            meter1="0000000",
            meter2="0000000",
            meter3="0000000",
            meter4="0000000",
            log_time=NOW - timedelta(seconds=age),
        ),
        thresholds=DeviceThresholds(
            device_id=device_id,
            ang2_lower_limit=D("8800"),
            ang3_lower_limit=D("750"),
            ang5_lower_limit=D(line_limit),
            ang6_lower_limit=D("8500"),
            http_post_interval=10,
        ),
    )


@pytest.fixture
def device_a():
    return snapshot(
        "TEST-A", "0.872", "0.210",
        "1.445", "2.087", "250", 11,
    )


@pytest.fixture
def device_b():
    return snapshot(
        "TEST-B", "4.643", "0.436",
        "1.977", "2.002", "1750", 11,
    )


@pytest.fixture
def device_c():
    return snapshot(
        "TEST-C", "0.263", "1.646",
        "1.773", "1.211", "1750", 16293,
    )


def test_observed_low_gas_device(device_a):
    result = evaluate_device(device_a, now=NOW)

    assert result.connectivity == Connectivity.ONLINE
    assert result.classification == Classification.LOW
    assert result.tank_level_status == AlarmStatus.ALERT
    assert result.line_pressure_status == AlarmStatus.SAFE
    assert result.operation_status == AlarmStatus.ALERT
    assert result.gas_alarm_status == AlarmStatus.UNKNOWN
    assert result.power_status == HealthStatus.OK
    assert result.system_status == HealthStatus.OK


def test_observed_high_gas_device(device_b):
    result = evaluate_device(device_b, now=NOW)

    assert result.connectivity == Connectivity.ONLINE
    assert result.classification == Classification.NORMAL
    assert result.tank_level_status == AlarmStatus.SAFE
    assert result.line_pressure_status == AlarmStatus.ALERT
    assert result.operation_status == AlarmStatus.ALERT
    assert result.gas_alarm_status == AlarmStatus.UNKNOWN
    assert result.power_status == HealthStatus.OK
    assert result.system_status == HealthStatus.OK


def test_observed_stale_device(device_c):
    result = evaluate_device(device_c, now=NOW)

    assert result.connectivity == Connectivity.OFFLINE
    assert result.classification == Classification.UNKNOWN
    assert result.tank_level_status == AlarmStatus.UNKNOWN
    assert result.line_pressure_status == AlarmStatus.UNKNOWN
    assert result.gas_alarm_status == AlarmStatus.UNKNOWN
    assert result.operation_status == AlarmStatus.UNKNOWN
    assert result.power_status == HealthStatus.UNKNOWN
    assert result.system_status == HealthStatus.FAULT

    # Last-known reading is retained, not treated as current.
    assert result.telemetry.gas_percentage.value == D("5")


@pytest.mark.parametrize(
    "fixture_name, gas, tank, line",
    [
        ("device_a", "17", "5.78", "0.8348"),
        ("device_b", "93", "7.91", "0.8008"),
        ("device_c", "5", "7.09", "0.4844"),
    ],
)
def test_observed_conversions(
    request, fixture_name, gas, tank, line
):
    source = request.getfixturevalue(fixture_name)
    result = process_telemetry(source.telemetry)

    assert result.gas_percentage.value == D(gas)
    assert result.tank_pressure_bar.value == D(tank)
    assert result.line_pressure_bar.value == D(line)

    assert result.gas_percentage.quality == ReadingQuality.VALID
    assert result.tank_pressure_bar.quality == ReadingQuality.VALID
    assert result.line_pressure_bar.quality == ReadingQuality.VALID

    assert result.gas_detector_percentage.value is None
    assert (
        result.gas_detector_percentage.quality
        == ReadingQuality.INVALID
    )


def test_registered_without_telemetry():
    source = DeviceSnapshot(
        identity=DeviceIdentity(device_id="TEST-D")
    )

    result = evaluate_device(source, now=NOW)

    assert result.telemetry is None
    assert result.connectivity == Connectivity.UNKNOWN
    assert result.classification == Classification.UNKNOWN
    assert result.operation_status == AlarmStatus.UNKNOWN
    assert result.gas_alarm_status == AlarmStatus.UNKNOWN
    assert result.system_status == HealthStatus.UNKNOWN


@pytest.mark.parametrize(
    "age, expected",
    [
        (0, Connectivity.ONLINE),
        (40, Connectivity.ONLINE),
        (41, Connectivity.OFFLINE),
        (-1, Connectivity.UNKNOWN),
    ],
)
def test_connectivity_boundaries(age, expected):
    source = snapshot(
        "TEST-BOUNDARY", "4.643", "0.436",
        "1.977", "2.002", "1750", age,
    )

    result = evaluate_device(source, now=NOW)
    assert result.connectivity == expected


def initial_high_state(source):
    result = evaluate_device(source, now=NOW)

    state = update_device_state(
        result,
        max_sample_gap_seconds=20,
    )

    assert state.high_level_duration_seconds == 0
    assert state.high_level_since is not None

    return state


def test_duplicate_sample_does_not_extend_duration(device_b):
    previous = initial_high_state(device_b)

    result = evaluate_device(
        device_b,
        now=NOW + timedelta(seconds=10),
    )

    state = update_device_state(
        result,
        previous,
        max_sample_gap_seconds=20,
    )

    assert state.high_level_duration_seconds == 0
    assert state.high_level_since == previous.high_level_since


def test_new_sample_extends_duration(device_b):
    previous = initial_high_state(device_b)

    telemetry = device_b.telemetry.model_copy(
        update={
            "log_time": device_b.telemetry.log_time
            + timedelta(seconds=10)
        }
    )

    source = device_b.model_copy(
        update={"telemetry": telemetry}
    )

    result = evaluate_device(
        source,
        now=NOW + timedelta(seconds=10),
    )

    state = update_device_state(
        result,
        previous,
        max_sample_gap_seconds=20,
    )

    assert state.high_level_duration_seconds == 10


def test_excessive_sample_gap_resets_duration(device_b):
    previous = initial_high_state(device_b)

    telemetry = device_b.telemetry.model_copy(
        update={
            "log_time": device_b.telemetry.log_time
            + timedelta(seconds=30)
        }
    )

    source = device_b.model_copy(
        update={"telemetry": telemetry}
    )

    result = evaluate_device(
        source,
        now=NOW + timedelta(seconds=30),
    )

    state = update_device_state(
        result,
        previous,
        max_sample_gap_seconds=20,
    )

    assert state.high_level_duration_seconds == 0
    assert state.high_level_since == telemetry.log_time


def test_offline_high_level_resets_duration(device_b):
    previous = initial_high_state(device_b)

    result = evaluate_device(
        device_b,
        now=NOW + timedelta(seconds=41),
    )

    state = update_device_state(
        result,
        previous,
        max_sample_gap_seconds=20,
    )

    assert state.connectivity == Connectivity.OFFLINE
    assert state.high_level_since is None
    assert state.high_level_duration_seconds == 0
