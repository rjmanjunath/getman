from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest

from backend.integrations.data_logger.mapper import (
    map_snapshot,
    normalize_timestamp,
)

from backend.integrations.data_logger.repository import (
    RepositoryDataError,
    InMemoryDeviceRepository,
)

from services.device_status import (
    evaluate_device,
    Connectivity,
    Classification,
)


DEVICE = {
    "device_id": "DEV-001",
    "customer_name": "Simulated Customer",
    "address": "Simulated Site",
    "coordinates": "12.97,77.59",
}

NOW = datetime(
    2026, 1, 1, 12, 0,
    tzinfo=timezone.utc,
)

IST = timezone(timedelta(hours=5, minutes=30))


def test_identity_mapping():
    result = map_snapshot(DEVICE)

    assert result.identity.device_id == "DEV-001"
    assert result.identity.device_location == "Simulated Site"
    assert result.identity.customer_name == "Simulated Customer"


def test_missing_optional_records():
    result = map_snapshot(DEVICE)

    assert result.telemetry is None
    assert result.thresholds is None
    assert result.identity.product_model is None


def test_device_metadata():
    result = map_snapshot(
        DEVICE,
        home_config={
            "device_id": "DEV-001",
            "product_model": "TEST-MODEL",
            "firmware_version": "1.0",
        },
    )

    assert result.identity.product_model == "TEST-MODEL"
    assert result.identity.firmware_version == "1.0"


def test_raw_decimal_mapping():
    result = map_snapshot(
        DEVICE,
        telemetry={
            "device_id": "DEV-001",
            "gas_level": "2.345",
            "meter1": "001234.50",
        },
    )

    assert result.telemetry.gas_level == Decimal("2.345")
    assert result.telemetry.meter1 == "001234.50"
    assert result.telemetry.log_time is None


def test_missing_timestamp():
    assert normalize_timestamp(
        None, source_timezone=None
    ) is None


def test_aware_timestamp():
    assert normalize_timestamp(
        NOW, source_timezone=None
    ) == NOW


def test_naive_ist_conversion():
    value = datetime(2026, 1, 1, 17, 30)

    assert normalize_timestamp(
        value, source_timezone=IST
    ) == NOW


def test_naive_utc_conversion():
    assert normalize_timestamp(
        NOW.replace(tzinfo=None),
        source_timezone=timezone.utc,
    ) == NOW


def test_aware_offset_conversion():
    assert normalize_timestamp(
        NOW.astimezone(IST),
        source_timezone=None,
    ) == NOW


def test_missing_source_timezone_rejected():
    with pytest.raises(RepositoryDataError):
        normalize_timestamp(
            NOW.replace(tzinfo=None),
            source_timezone=None,
        )


def test_invalid_timestamp_type():
    with pytest.raises(RepositoryDataError):
        normalize_timestamp(
            "2026-01-01",
            source_timezone=timezone.utc,
        )


@pytest.mark.parametrize(
    "record_name",
    [
        "telemetry",
        "analog",
        "slave_config",
        "home_config",
    ],
)
def test_mismatched_record_identity(record_name):
    with pytest.raises(RepositoryDataError):
        map_snapshot(
            DEVICE,
            **{
                record_name: {
                    "device_id": "DEV-002"
                }
            },
        )


@pytest.mark.parametrize(
    "device_id",
    [None, "", " ", "X" * 46],
)
def test_invalid_device_identity(device_id):
    with pytest.raises(RepositoryDataError):
        map_snapshot({
            "device_id": device_id
        })


def test_threshold_mapping():
    result = map_snapshot(
        DEVICE,
        analog={
            "device_id": "DEV-001",
            "ang3_lower_limit": "1000",
        },
        slave_config={
            "device_id": "DEV-001",
            "http_post_interval": 30,
        },
    )

    assert result.thresholds.ang3_lower_limit == Decimal("1000")
    assert result.thresholds.http_post_interval == 30
    assert result.thresholds.ang2_lower_limit is None


def test_partial_threshold_configuration():
    result = map_snapshot(
        DEVICE,
        slave_config={
            "device_id": "DEV-001",
            "http_post_interval": 30,
        },
    )

    assert result.thresholds.http_post_interval == 30
    assert result.thresholds.ang3_lower_limit is None


def test_invalid_numeric_rejected():
    with pytest.raises(RepositoryDataError):
        map_snapshot(
            DEVICE,
            telemetry={
                "device_id": "DEV-001",
                "gas_level": "invalid",
            },
        )


def test_sensitive_fields_not_copied():
    result = map_snapshot({
        **DEVICE,
        "device_password": "SIMULATED-SECRET",
        "session_id": "SIMULATED-SESSION",
        "config_password": "SIMULATED-CONFIG",
    })

    serialized = result.model_dump_json()

    assert "SIMULATED-SECRET" not in serialized
    assert "SIMULATED-SESSION" not in serialized
    assert "SIMULATED-CONFIG" not in serialized


def test_source_records_not_modified():
    record = {
        "device_id": "DEV-001",
        "gas_level": "3",
    }

    original = record.copy()

    map_snapshot(DEVICE, telemetry=record)

    assert record == original


def test_complete_pipeline():
    snapshot = map_snapshot(
        DEVICE,
        telemetry={
            "device_id": "DEV-001",
            "gas_level": "3",
            "gas_detector": "4",
            "tank_pressure": "3",
            "line_pressure": "2",
            "power_level": 2,
            "log_time": NOW,
        },
        analog={
            "device_id": "DEV-001",
            "ang2_lower_limit": "8000",
            "ang3_lower_limit": "1000",
            "ang5_lower_limit": "500",
            "ang6_lower_limit": "1000",
        },
        slave_config={
            "device_id": "DEV-001",
            "http_post_interval": 30,
        },
    )

    repo = InMemoryDeviceRepository([snapshot])

    status = evaluate_device(
        repo.get_snapshot("DEV-001"),
        now=NOW,
    )

    assert status.connectivity == Connectivity.ONLINE
    assert status.classification == Classification.NORMAL
    assert status.telemetry.gas_percentage.value == Decimal("60")
