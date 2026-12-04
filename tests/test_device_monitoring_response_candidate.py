"""Offline dashboard response contract regression."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity, DeviceSnapshot,
    DeviceThresholds, RawTelemetry,
)
from services.device_status import Connectivity
from services.device_monitoring_candidate import (
    TelemetryFreshness, evaluate_monitoring,
)
from services.device_monitoring_response_candidate import (
    build_monitoring_response,
)

D = Decimal
NOW = datetime(2026, 11, 24, 12, 23, 22,
               tzinfo=timezone.utc)

def snapshot(age=11, detector="0.436"):
    return DeviceSnapshot(
        identity=DeviceIdentity(
            device_id="TEST-B",
            customer_name="PRIVATE-CUSTOMER-MARKER",
            device_location="PRIVATE-ADDRESS-MARKER",
            coordinates="PRIVATE-COORDINATES-MARKER",
            product_model="PRIVATE-MODEL-MARKER",
            firmware_version="PRIVATE-FIRMWARE-MARKER",
        ),
        telemetry=RawTelemetry(
            device_id="TEST-B",
            gas_level=D("4.643"),
            gas_detector=D(detector),
            tank_pressure=D("1.977"),
            line_pressure=D("2.002"),
            power_level=12,
            meter1="PRIVATE-METER-MARKER",
            log_time=NOW-timedelta(seconds=age),
        ),
        thresholds=DeviceThresholds(
            device_id="TEST-B",
            ang2_lower_limit=D("8800"),
            ang3_lower_limit=D("750"),
            ang5_lower_limit=D("1750"),
            ang6_lower_limit=D("8500"),
            http_post_interval=10,
        ),
    )


def change_telemetry(source, **updates):
    return source.model_copy(update={
        "telemetry": source.telemetry.model_copy(
            update=updates)
    })

def monitor(source=None, now=NOW, previous=None):
    return evaluate_monitoring(
        snapshot() if source is None else source,
        now=now, previous=previous,
        max_sample_gap_seconds=20,
    )

def response(source=None, now=NOW, previous=None):
    return build_monitoring_response(
        monitor(source, now, previous))

def test_current_measurements():
    r = response()
    assert r["response_version"] == "1.0"
    assert r["device_id"] == "TEST-B"
    assert r["freshness"] == "CURRENT"
    assert r["connectivity"] == "ONLINE"
    assert r["classification"] == "NORMAL"
    assert r["sample_age_seconds"] == 11.0
    m = r["current_measurements"]
    assert m["conversion_profile"] == "GASMAN_REFERENCE_V1"
    for key, value, unit in [
        ("gas_percentage", "93", "percent"),
        ("tank_pressure_bar", "7.91", "bar"),
        ("line_pressure_bar", "0.8008", "bar"),
    ]:
        assert m[key] == {
            "value": value, "quality": "VALID", "unit": unit
        }
    assert r["last_known_measurements"] == m


def test_stale_measurements():
    r = response(snapshot(age=16293))
    assert r["freshness"] == "STALE"
    assert r["connectivity"] == "OFFLINE"
    assert r["classification"] == "UNKNOWN"
    assert r["current_measurements"] is None
    assert r["sample_age_seconds"] == 16293.0
    assert r["last_known_measurements"]["gas_percentage"]["value"] == "93"
    assert r["current_gas_alarm"] == "UNKNOWN"
    assert r["system_status"] == "FAULT"

def test_missing_telemetry():
    r = response(DeviceSnapshot(
        identity=DeviceIdentity(device_id="TEST-D")))
    assert r["freshness"] == "MISSING"
    assert r["connectivity"] == "UNKNOWN"
    for key in ("current_measurements", "last_known_measurements",
                "last_log_time", "sample_age_seconds"):
        assert r[key] is None
    assert not r["telemetry_record_available"]
    assert not r["configuration_available"]

def test_missing_configuration():
    r = response(snapshot().model_copy(update={"thresholds": None}))
    assert r["freshness"] == "UNKNOWN"
    assert r["current_measurements"] is None
    assert r["last_known_measurements"] is not None
    assert r["telemetry_record_available"]
    assert not r["configuration_available"]

def test_invalid_detector():
    r = response()
    assert r["current_measurements"]["gas_detector_percentage"] == {
        "value": None, "quality": "INVALID", "unit": "percent"}
    assert r["current_gas_alarm"] == "UNKNOWN"

def test_missing_sensor():
    r = response(change_telemetry(snapshot(), tank_pressure=None))
    assert r["current_measurements"]["tank_pressure_bar"] == {
        "value": None, "quality": "MISSING", "unit": "bar"}


@pytest.mark.parametrize("timestamp", [
    None, NOW.replace(tzinfo=None),
    NOW + timedelta(seconds=1),
])
def test_invalid_timestamp(timestamp):
    r = response(change_telemetry(snapshot(), log_time=timestamp))
    assert r["freshness"] == "UNKNOWN"
    for key in ("last_log_time", "sample_age_seconds",
                "current_measurements", "last_known_measurements"):
        assert r[key] is None

def test_json_compatibility():
    r = response()
    decoded = json.loads(json.dumps(r, allow_nan=False, sort_keys=True))
    assert decoded == r
    assert isinstance(
        decoded["current_measurements"]["line_pressure_bar"]["value"], str)

def test_sensitive_information_excluded():
    encoded = json.dumps(response(), allow_nan=False)
    for forbidden in (
        "PRIVATE-", "customer_name", "device_location",
        "coordinates", "product_model", "firmware_version",
        "raw_value", "meter1", "meter2", "meter3", "meter4",
        "power_level", "ang2_lower_limit", "ang3_lower_limit",
        "ang5_lower_limit", "ang6_lower_limit",
    ):
        assert forbidden not in encoded


def test_exact_response_contract():
    r = response()
    assert set(r) == set("""
        response_version device_id evaluated_at last_log_time
        sample_age_seconds freshness connectivity classification
        current_measurements last_known_measurements
        tank_level_status line_pressure_status operation_status
        power_status system_status current_gas_alarm latched_gas_alarm
        high_level_duration_seconds telemetry_record_available
        configuration_available
    """.split())
    for field in ("current_measurements", "last_known_measurements"):
        m = r[field]
        assert set(m) == {
            "conversion_profile", "gas_percentage",
            "gas_detector_percentage", "tank_pressure_bar",
            "line_pressure_bar"}
        for name, reading in m.items():
            if name != "conversion_profile":
                assert set(reading) == {"value", "quality", "unit"}

def test_utc_normalization():
    ist = timezone(timedelta(hours=5, minutes=30))
    source = snapshot()
    source = change_telemetry(
        source, log_time=source.telemetry.log_time.astimezone(ist))
    r = response(source, now=NOW.astimezone(ist))
    assert r["evaluated_at"] == "2026-11-24T12:23:22Z"
    assert r["last_log_time"] == "2026-11-24T12:23:11Z"
    assert r["sample_age_seconds"] == 11.0


def test_alarm_latch_preserved():
    source = snapshot(detector="21")
    first = monitor(source)
    r = response(source, now=NOW+timedelta(seconds=41),
                 previous=first.state)
    assert r["current_gas_alarm"] == "UNKNOWN"
    assert r["latched_gas_alarm"] == "ISSUE"

def test_high_level_duration():
    source = snapshot()
    first = monitor(source)
    updated = change_telemetry(
        source, log_time=source.telemetry.log_time
        + timedelta(seconds=10))
    r = response(updated, now=NOW+timedelta(seconds=10),
                 previous=first.state)
    assert r["high_level_duration_seconds"] == 10.0

@pytest.mark.parametrize("component", [
    "status", "state", "telemetry",
])
def test_identity_mismatch(component):
    r = monitor()
    if component == "status":
        r = replace(r, status=replace(r.status, device_id="WRONG"))
    elif component == "state":
        r = replace(r, state=replace(r.state, device_id="WRONG"))
    else:
        t = replace(r.status.telemetry, device_id="WRONG")
        r = replace(r, status=replace(r.status, telemetry=t))
    with pytest.raises(ValueError, match="identity"):
        build_monitoring_response(r)


def test_evaluation_timestamp_mismatch():
    r = monitor()
    s = replace(r.state, evaluated_at=NOW+timedelta(seconds=1))
    with pytest.raises(ValueError, match="timestamp mismatch"):
        build_monitoring_response(replace(r, state=s))

def test_connectivity_mismatch():
    r = monitor()
    s = replace(r.state, connectivity=Connectivity.OFFLINE)
    with pytest.raises(ValueError, match="Connectivity mismatch"):
        build_monitoring_response(replace(r, state=s))

def test_invalid_freshness():
    r = replace(monitor(), freshness="UNRECOGNIZED")
    with pytest.raises(ValueError, match="freshness"):
        build_monitoring_response(r)

@pytest.mark.parametrize("source_age, freshness", [
    (41, TelemetryFreshness.CURRENT),
    (11, TelemetryFreshness.STALE),
    (11, TelemetryFreshness.MISSING),
])
def test_freshness_contradiction(source_age, freshness):
    r = monitor(snapshot(age=source_age))
    r = replace(r, freshness=freshness)
    with pytest.raises(ValueError):
        build_monitoring_response(r)


@pytest.mark.parametrize("age", [
    -1, float("nan"), float("inf"), True, 12,
])
def test_invalid_sample_age(age):
    r = replace(monitor(), sample_age_seconds=age)
    with pytest.raises(ValueError):
        build_monitoring_response(r)

def test_invalid_input_type():
    with pytest.raises(TypeError, match="DeviceMonitoringResult"):
        build_monitoring_response({})

@pytest.mark.parametrize("value", [
    D("NaN"), D("Infinity"), D("-Infinity"),
])
def test_nonfinite_sensor_value(value):
    r = monitor()
    t = r.status.telemetry
    corrupted = replace(
        t, gas_percentage=replace(t.gas_percentage, value=value))
    r = replace(r, status=replace(r.status, telemetry=corrupted))
    with pytest.raises(ValueError, match="Nonfinite measurement"):
        build_monitoring_response(r)
