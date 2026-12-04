from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from backend.integrations.data_logger.models import RawTelemetry

from services.telemetry_processor import (
    ReadingQuality,
    process_telemetry,
)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("0", "0"),
        ("1", "20"),
        ("2.5", "50"),
        ("4.25", "85"),
        ("5", "100"),
        ("2.525", "51"),
    ],
)
def test_gas_conversion(raw, expected):
    result = process_telemetry(
        RawTelemetry(
            device_id="TEST-001",
            gas_level=raw,
        )
    )

    assert result.gas_percentage.value == Decimal(expected)
    assert result.gas_percentage.quality == ReadingQuality.VALID


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("4", "0"),
        ("8", "25"),
        ("12", "50"),
        ("16", "75"),
        ("20", "100"),
    ],
)
def test_detector_conversion(raw, expected):
    result = process_telemetry(
        RawTelemetry(
            device_id="TEST-001",
            gas_detector=raw,
        )
    )

    assert result.gas_detector_percentage.value == Decimal(expected)
    assert result.gas_detector_percentage.quality == ReadingQuality.VALID


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("0", "0.00"),
        ("2.5", "10.00"),
        ("5", "20.00"),
        ("3.123", "12.49"),
    ],
)
def test_tank_pressure(raw, expected):
    result = process_telemetry(
        RawTelemetry(
            device_id="TEST-001",
            tank_pressure=raw,
        )
    )

    assert result.tank_pressure_bar.value == Decimal(expected)
    assert result.tank_pressure_bar.quality == ReadingQuality.VALID


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("0", "0.0000"),
        ("2.5", "1.0000"),
        ("5", "2.0000"),
        ("1.234", "0.4936"),
    ],
)
def test_line_pressure(raw, expected):
    result = process_telemetry(
        RawTelemetry(
            device_id="TEST-001",
            line_pressure=raw,
        )
    )

    assert result.line_pressure_bar.value == Decimal(expected)
    assert result.line_pressure_bar.quality == ReadingQuality.VALID


@pytest.mark.parametrize(
    "field, output, raw",
    [
        ("gas_level", "gas_percentage", "-0.001"),
        ("gas_level", "gas_percentage", "5.001"),
        ("gas_detector", "gas_detector_percentage", "3.999"),
        ("gas_detector", "gas_detector_percentage", "20.001"),
        ("tank_pressure", "tank_pressure_bar", "-1"),
        ("tank_pressure", "tank_pressure_bar", "6"),
        ("line_pressure", "line_pressure_bar", "-1"),
        ("line_pressure", "line_pressure_bar", "6"),
    ],
)
def test_invalid_readings(field, output, raw):
    result = process_telemetry(
        RawTelemetry(
            device_id="TEST-001",
            **{field: raw},
        )
    )

    reading = getattr(result, output)

    assert reading.raw_value == Decimal(raw)
    assert reading.value is None
    assert reading.quality == ReadingQuality.INVALID


@pytest.mark.parametrize(
    "field",
    [
        "gas_percentage",
        "gas_detector_percentage",
        "tank_pressure_bar",
        "line_pressure_bar",
    ],
)
def test_missing_readings(field):
    result = process_telemetry(
        RawTelemetry(device_id="TEST-001")
    )

    reading = getattr(result, field)

    assert reading.raw_value is None
    assert reading.value is None
    assert reading.quality == ReadingQuality.MISSING


def test_complete_telemetry():
    result = process_telemetry(
        RawTelemetry(
            device_id="TEST-001",
            gas_level="2.5",
            gas_detector="8",
            tank_pressure="3",
            line_pressure="2.5",
        )
    )

    assert result.device_id == "TEST-001"
    assert result.gas_percentage.value == Decimal("50")
    assert result.gas_detector_percentage.value == Decimal("25")
    assert result.tank_pressure_bar.value == Decimal("12.00")
    assert result.line_pressure_bar.value == Decimal("1.0000")
    assert result.conversion_profile == "GASMAN_REFERENCE_V1"


def test_mixed_quality():
    result = process_telemetry(
        RawTelemetry(
            device_id="TEST-001",
            gas_level="2.5",
            gas_detector="21",
        )
    )

    assert result.gas_percentage.quality == ReadingQuality.VALID
    assert result.gas_detector_percentage.quality == ReadingQuality.INVALID
    assert result.tank_pressure_bar.quality == ReadingQuality.MISSING


def test_immutable_result():
    result = process_telemetry(
        RawTelemetry(device_id="TEST-001")
    )

    with pytest.raises(FrozenInstanceError):
        result.device_id = "TEST-002"
