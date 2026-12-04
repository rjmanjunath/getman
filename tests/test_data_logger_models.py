from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    RawTelemetry,
    DeviceThresholds,
    DeviceSnapshot,
)


def test_valid_device_identity():
    device = DeviceIdentity(
        device_id="TEST-001",
        customer_name="Test Customer",
    )
    assert device.device_id == "TEST-001"


@pytest.mark.parametrize("device_id", ["", "X" * 46])
def test_invalid_device_id(device_id):
    with pytest.raises(ValidationError):
        DeviceIdentity(device_id=device_id)


def test_decimal_precision():
    telemetry = RawTelemetry(
        device_id="TEST-001",
        gas_level="2.345",
        tank_pressure="3.125",
        line_pressure="1.234",
    )

    assert telemetry.gas_level == Decimal("2.345")
    assert telemetry.tank_pressure == Decimal("3.125")
    assert telemetry.line_pressure == Decimal("1.234")


def test_missing_readings_remain_unknown():
    telemetry = RawTelemetry(device_id="TEST-001")

    assert telemetry.gas_level is None
    assert telemetry.gas_detector is None
    assert telemetry.tank_pressure is None
    assert telemetry.line_pressure is None
    assert telemetry.power_level is None
    assert telemetry.log_time is None


def test_zero_is_not_missing():
    telemetry = RawTelemetry(
        device_id="TEST-001",
        gas_level="0",
    )

    assert telemetry.gas_level == Decimal("0")
    assert telemetry.gas_level is not None


@pytest.mark.parametrize(
    "value",
    ["NaN", "Infinity", "-Infinity", "invalid"],
)
def test_invalid_numeric_values(value):
    with pytest.raises(ValidationError):
        RawTelemetry(
            device_id="TEST-001",
            gas_level=value,
        )


def test_unexpected_fields_rejected():
    with pytest.raises(ValidationError):
        DeviceIdentity(
            device_id="TEST-001",
            unexpected_field="invalid",
        )


def test_model_is_immutable():
    device = DeviceIdentity(device_id="TEST-001")

    with pytest.raises(ValidationError):
        device.device_id = "TEST-002"


def test_aware_timestamp_preserved():
    timestamp = datetime(
        2026, 1, 1, 10, 0,
        tzinfo=timezone.utc,
    )

    telemetry = RawTelemetry(
        device_id="TEST-001",
        log_time=timestamp,
    )

    assert telemetry.log_time == timestamp
    assert telemetry.log_time.tzinfo is not None


def test_device_thresholds():
    thresholds = DeviceThresholds(
        device_id="TEST-001",
        ang2_lower_limit="8000",
        ang3_lower_limit="1000",
        ang5_lower_limit="500",
        ang6_lower_limit="1000",
        http_post_interval=30,
    )

    assert thresholds.ang3_lower_limit == Decimal("1000")
    assert thresholds.http_post_interval == 30


def test_missing_thresholds():
    thresholds = DeviceThresholds(device_id="TEST-001")

    assert thresholds.ang2_lower_limit is None
    assert thresholds.ang3_lower_limit is None
    assert thresholds.http_post_interval is None


def test_complete_snapshot():
    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(
            device_id="TEST-001",
        ),
        telemetry=RawTelemetry(
            device_id="TEST-001",
            gas_level="2.5",
        ),
        thresholds=DeviceThresholds(
            device_id="TEST-001",
            http_post_interval=30,
        ),
    )

    assert snapshot.identity.device_id == "TEST-001"
    assert snapshot.telemetry.gas_level == Decimal("2.5")
    assert snapshot.thresholds.http_post_interval == 30


def test_snapshot_without_telemetry():
    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(
            device_id="TEST-001",
        ),
    )

    assert snapshot.telemetry is None
    assert snapshot.thresholds is None


def test_snapshot_rejects_mismatched_device_ids():
    try:
        DeviceSnapshot(
            identity=DeviceIdentity(
                device_id="TEST-001",
            ),
            telemetry=RawTelemetry(
                device_id="TEST-002",
            ),
        )
    except ValidationError:
        return

    assert False, "Snapshot accepted mismatched device IDs"



def test_snapshot_rejects_mismatched_thresholds():
    with pytest.raises(ValidationError):
        DeviceSnapshot(
            identity=DeviceIdentity(
                device_id="TEST-001",
            ),
            thresholds=DeviceThresholds(
                device_id="TEST-002",
            ),
        )


def test_snapshot_rejects_both_mismatched():
    with pytest.raises(ValidationError):
        DeviceSnapshot(
            identity=DeviceIdentity(
                device_id="TEST-001",
            ),
            telemetry=RawTelemetry(
                device_id="TEST-002",
            ),
            thresholds=DeviceThresholds(
                device_id="TEST-003",
            ),
        )


def test_snapshot_accepts_matching_thresholds_only():
    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(
            device_id="TEST-001",
        ),
        thresholds=DeviceThresholds(
            device_id="TEST-001",
        ),
    )

    assert snapshot.telemetry is None
    assert snapshot.thresholds.device_id == "TEST-001"


def test_snapshot_accepts_matching_telemetry_only():
    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(
            device_id="TEST-001",
        ),
        telemetry=RawTelemetry(
            device_id="TEST-001",
        ),
    )

    assert snapshot.thresholds is None
    assert snapshot.telemetry.device_id == "TEST-001"


def test_snapshot_rejects_case_mismatch():
    with pytest.raises(ValidationError):
        DeviceSnapshot(
            identity=DeviceIdentity(
                device_id="TEST-001",
            ),
            telemetry=RawTelemetry(
                device_id="test-001",
            ),
        )
