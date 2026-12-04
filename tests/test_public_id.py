"""Tests for GETMAN V1 public ID formatting."""

from datetime import datetime, timezone, timedelta

import pytest

from services.public_id import generate_public_id


def test_gas_task_id():
    created = datetime(2026, 11, 23, 10, 30, tzinfo=timezone.utc)
    assert generate_public_id("gas_task", 125, created) == (
        "GAS-20261123-000125"
    )


def test_driver_id():
    created = datetime(2026, 11, 23, 12, 0,
                       tzinfo=timezone(timedelta(hours=5, minutes=30)))
    assert generate_public_id("driver", 7, created) == (
        "DRV-20261123-000007"
    )


def test_timezone_date_boundary():
    created = datetime(2026, 11, 22, 20, 0, tzinfo=timezone.utc)
    assert generate_public_id("vendor", 1, created) == (
        "VEN-20261123-000001"
    )


def test_suffix_grows_beyond_six_digits():
    created = datetime(2026, 11, 23, tzinfo=timezone.utc)
    assert generate_public_id("auction", 1234567, created) == (
        "AUC-20261123-1234567"
    )


@pytest.mark.parametrize("record_type", [
    "vendor", "driver", "technician", "auction",
    "gas_task", "service_task", "gas_invoice",
    "service_invoice", "payout",
])
def test_supported_record_types(record_type):
    created = datetime(2026, 11, 23, tzinfo=timezone.utc)
    result = generate_public_id(record_type, 1, created)
    assert result.endswith("-000001")


@pytest.mark.parametrize("bad_id", [0, -1, True, 1.5, "5"])
def test_invalid_numeric_id(bad_id):
    created = datetime(2026, 11, 23, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        generate_public_id("vendor", bad_id, created)


def test_unknown_type_rejected():
    created = datetime(2026, 11, 23, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        generate_public_id("unknown", 1, created)


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        generate_public_id("vendor", 1, datetime(2026, 11, 23))
