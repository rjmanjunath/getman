"""Offline regression tests for GETMAN dashboard aggregation."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity, DeviceSnapshot,
    DeviceThresholds, RawTelemetry,
)
from services.device_monitoring_candidate import evaluate_monitoring
from services.device_dashboard_candidate import build_dashboard_response

D = Decimal
NOW = datetime(2026, 11, 24, 12, 23, 22, tzinfo=timezone.utc)

def snapshot(device_id="TEST-B", gas="4.643", age=11,
             detector="0.436"):
    return DeviceSnapshot(
        identity=DeviceIdentity(
            device_id=device_id,
            customer_name="PRIVATE-CUSTOMER-MARKER",
            device_location="PRIVATE-ADDRESS-MARKER",
            coordinates="PRIVATE-COORDINATES-MARKER",
            product_model="PRIVATE-MODEL-MARKER",
            firmware_version="PRIVATE-FIRMWARE-MARKER",
        ),
        telemetry=RawTelemetry(
            device_id=device_id, gas_level=D(gas),
            gas_detector=D(detector),
            tank_pressure=D("1.977"),
            line_pressure=D("2.002"), power_level=12,
            meter1="PRIVATE-METER-MARKER",
            log_time=NOW-timedelta(seconds=age),
        ),
        thresholds=DeviceThresholds(
            device_id=device_id, ang2_lower_limit=D("8800"),
            ang3_lower_limit=D("750"), ang5_lower_limit=D("1750"),
            ang6_lower_limit=D("8500"), http_post_interval=10,
        ),
    )


def change_telemetry(source, **updates):
    return source.model_copy(update={
        "telemetry": source.telemetry.model_copy(update=updates)
    })

def monitor(source=None, now=NOW, previous=None):
    return evaluate_monitoring(
        snapshot() if source is None else source,
        now=now,
        previous=previous,
        max_sample_gap_seconds=20,
    )

def population():
    a = snapshot("TEST-A", gas="0.872")
    b = snapshot("TEST-B")
    c = snapshot("TEST-C", gas="0.263", age=41)
    d = DeviceSnapshot(
        identity=DeviceIdentity(device_id="TEST-D")
    )
    e = snapshot("TEST-E", gas="0.263")
    f = change_telemetry(
        snapshot("TEST-F"), log_time=None
    )
    return [monitor(s) for s in (a, b, c, d, e, f)]

def dashboard(results, now=NOW):
    return build_dashboard_response(
        results, evaluated_at=now
    )


def test_dashboard_contract():
    result = dashboard([monitor()])
    assert set(result) == {
        "dashboard_version", "evaluated_at",
        "population_scope", "summary", "devices",
    }
    assert result["dashboard_version"] == "1.0"
    assert result["population_scope"] == "SUPPLIED_DEVICES"
    assert result["evaluated_at"] == "2026-11-24T12:23:22Z"
    assert len(result["summary"]) == 13
    assert len(result["devices"][0]) == 20

def test_empty_population():
    result = dashboard([])
    assert result["devices"] == []
    assert result["summary"]["total_devices"] == 0
    for key, counts in result["summary"].items():
        if key != "total_devices":
            assert counts and all(v == 0 for v in counts.values())

def test_single_device():
    result = dashboard([monitor()])
    s = result["summary"]
    assert s["total_devices"] == 1
    assert s["connectivity"] == {"ONLINE": 1, "OFFLINE": 0, "UNKNOWN": 0}
    assert s["classification"]["NORMAL"] == 1
    assert s["freshness"]["CURRENT"] == 1
    assert result["devices"][0]["device_id"] == "TEST-B"

def test_mixed_population_connectivity():
    s = dashboard(population())["summary"]
    assert s["total_devices"] == 6
    assert s["connectivity"] == {"ONLINE": 3, "OFFLINE": 1, "UNKNOWN": 2}

def test_mixed_population_classification():
    s = dashboard(population())["summary"]
    assert s["classification"] == {
        "NORMAL": 1, "LOW": 1, "CRITICAL": 1, "UNKNOWN": 3,
    }


def test_mixed_population_freshness():
    s = dashboard(population())["summary"]
    assert s["freshness"] == {
        "CURRENT": 3, "STALE": 1,
        "MISSING": 1, "UNKNOWN": 1,
    }

def test_mixed_population_availability():
    s = dashboard(population())["summary"]
    assert s["telemetry_records"] == {
        "available": 5, "missing": 1,
    }
    assert s["configuration_records"] == {
        "available": 5, "missing": 1,
    }

def test_missing_configuration():
    source = snapshot().model_copy(update={"thresholds": None})
    result = dashboard([monitor(source)])
    s = result["summary"]
    assert s["configuration_records"] == {
        "available": 0, "missing": 1,
    }
    assert s["telemetry_records"]["available"] == 1
    assert s["connectivity"]["UNKNOWN"] == 1
    assert s["freshness"]["UNKNOWN"] == 1
    assert s["classification"]["UNKNOWN"] == 1

def test_all_summary_groups_reconcile():
    result = dashboard(population())
    s = result["summary"]
    assert len(s) == 13
    assert len(result["devices"]) == s["total_devices"] == 6
    for field, counts in s.items():
        if field != "total_devices":
            assert sum(counts.values()) == 6, field
            assert all(type(v) is int and v >= 0
                       for v in counts.values())


def test_tank_level_aggregation():
    s = dashboard(population())["summary"]
    assert s["tank_level_status"] == {
        "SAFE": 1, "ALERT": 1, "ISSUE": 1, "UNKNOWN": 3,
    }

def test_line_pressure_aggregation():
    s = dashboard(population())["summary"]
    assert s["line_pressure_status"] == {
        "SAFE": 0, "ALERT": 3, "ISSUE": 0, "UNKNOWN": 3,
    }

def test_operation_aggregation():
    s = dashboard(population())["summary"]
    assert s["operation_status"] == {
        "SAFE": 0, "ALERT": 2, "ISSUE": 1, "UNKNOWN": 3,
    }

def test_latched_alarm_preserved_offline():
    source = snapshot(detector="21")
    first = monitor(source)
    later = NOW + timedelta(seconds=40)
    current = monitor(source, now=later, previous=first.state)
    s = dashboard([current], now=later)["summary"]
    assert s["connectivity"]["OFFLINE"] == 1
    assert s["current_gas_alarm"]["UNKNOWN"] == 1
    assert s["latched_gas_alarm"]["ISSUE"] == 1

def test_health_aggregation():
    s = dashboard(population())["summary"]
    assert s["power_status"] == {
        "OK": 3, "FAULT": 0, "UNKNOWN": 3,
    }
    assert s["system_status"] == {
        "OK": 3, "FAULT": 1, "UNKNOWN": 2,
    }


def test_duplicate_device_rejected():
    with pytest.raises(ValueError, match="Duplicate device identity"):
        dashboard([monitor(), monitor()])

def test_case_sensitive_device_identity():
    a = monitor(snapshot("TEST-B"))
    b = monitor(snapshot("test-b"))
    result = dashboard([a, b])
    assert result["summary"]["total_devices"] == 2
    assert [d["device_id"] for d in result["devices"]] == [
        "TEST-B", "test-b",
    ]

def test_evaluation_timestamp_mismatch():
    later = NOW + timedelta(seconds=1)
    a = monitor(snapshot("TEST-A"))
    b = monitor(snapshot("TEST-B"), now=later)
    with pytest.raises(ValueError, match="Evaluation timestamp mismatch"):
        dashboard([a, b])

def test_naive_evaluation_timestamp_rejected():
    with pytest.raises(ValueError, match="Aware evaluation timestamp"):
        dashboard([], now=NOW.replace(tzinfo=None))

def test_invalid_evaluation_timestamp_type():
    with pytest.raises(TypeError, match="Datetime required"):
        dashboard([], now="2026-11-24T12:23:22Z")

def test_equivalent_timezone_accepted():
    ist = timezone(timedelta(hours=5, minutes=30))
    result = dashboard([monitor()], now=NOW.astimezone(ist))
    assert result["evaluated_at"] == "2026-11-24T12:23:22Z"
    assert result["summary"]["total_devices"] == 1


@pytest.mark.parametrize("invalid", [None, 123, True, "invalid", b"x", {}])
def test_invalid_population_container(invalid):
    with pytest.raises(TypeError, match="Monitoring result iterable"):
        dashboard(invalid)

@pytest.mark.parametrize("invalid", [None, {}, "invalid", 123])
def test_invalid_population_member(invalid):
    with pytest.raises(TypeError, match="DeviceMonitoringResult required"):
        dashboard([monitor(), invalid])

def test_generator_population():
    result = dashboard(item for item in population())
    assert result["summary"]["total_devices"] == 6
    assert len(result["devices"]) == 6

def test_input_order_preserved():
    items = list(reversed(population()))
    result = dashboard(items)
    assert [d["device_id"] for d in result["devices"]] == [
        "TEST-F", "TEST-E", "TEST-D",
        "TEST-C", "TEST-B", "TEST-A",
    ]

def test_independent_dashboard_responses():
    items = population()
    first = dashboard(items)
    first["summary"]["connectivity"]["ONLINE"] = 999
    first["devices"][0]["device_id"] = "MODIFIED"
    second = dashboard(items)
    assert second["summary"]["connectivity"]["ONLINE"] == 3
    assert second["devices"][0]["device_id"] == "TEST-A"

def test_empty_after_nonempty_population():
    assert dashboard(population())["summary"]["total_devices"] == 6
    result = dashboard([])
    assert result["summary"]["total_devices"] == 0
    assert result["devices"] == []


def test_strict_json_serialization():
    result = dashboard(population())
    encoded = json.dumps(result, allow_nan=False)
    assert json.loads(encoded) == result

def test_private_metadata_excluded():
    encoded = json.dumps(dashboard(population()), allow_nan=False)
    assert "PRIVATE-" not in encoded
    for field in (
        "customer_name", "device_location", "coordinates",
        "product_model", "firmware_version", "meter1",
        "raw_value", "power_level",
    ):
        assert json.dumps(field) not in encoded

def test_stale_measurement_separation():
    result = dashboard(population())
    devices = {d["device_id"]: d for d in result["devices"]}
    assert devices["TEST-A"]["current_measurements"] is not None
    assert devices["TEST-C"]["current_measurements"] is None
    assert devices["TEST-C"]["last_known_measurements"] is not None
    for device_id in ("TEST-D", "TEST-F"):
        assert devices[device_id]["current_measurements"] is None
        assert devices[device_id]["last_known_measurements"] is None

@pytest.mark.parametrize("field,flag", [
    ("telemetry_record_available", "telemetry_record_available"),
    ("threshold_record_available", "configuration_available"),
])
def test_invalid_availability_flag(field, flag):
    item = replace(monitor(), **{field: 1})
    with pytest.raises(ValueError, match=f"Invalid availability flag: {flag}"):
        dashboard([item])
