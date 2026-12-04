from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from sqlalchemy.engine import URL

from backend.integrations.data_logger.mysql_repository import (
    MySQLDeviceRepository,
    GET_QUERY,
)

from backend.integrations.data_logger.repository import (
    RepositoryDataError,
)


def row(device_id="DEV-001"):
    return {
        "device_id": device_id,
        "customer_name": "Simulated Customer",
        "address": "Simulated Site",
        "coordinates": "12.97,77.59",
        "telemetry_id": device_id,
        "gas_level": Decimal("3"),
        "gas_detector": Decimal("4"),
        "tank_pressure": Decimal("3"),
        "line_pressure": Decimal("2"),
        "power_level": 2,
        "meter1": "100",
        "meter2": "200",
        "meter3": "300",
        "meter4": "400",
        "log_time": datetime(2026, 1, 1),
        "analog_id": device_id,
        "ang2_lower_limit": 8000,
        "ang3_lower_limit": 1000,
        "ang5_lower_limit": 500,
        "ang6_lower_limit": 1000,
        "slave_id": device_id,
        "http_post_interval": 30,
        "home_id": device_id,
        "product_model": "TEST-MODEL",
        "firmware_version": "1.0",
    }


def simulated_repository(rows):
    engine = MagicMock()

    engine.url = URL.create(
        "mysql+pymysql",
        host="127.0.0.1",
        database="data_logger",
    )

    connection = (
        engine.connect.return_value
        .__enter__.return_value
    )

    result = connection.execute.return_value

    result.mappings.return_value.fetchmany.return_value = rows

    repo = MySQLDeviceRepository(
        engine,
        source_timezone=timezone.utc,
    )

    return repo, engine, connection


def test_constructor_does_not_connect():
    repo, engine, connection = simulated_repository([])

    engine.connect.assert_not_called()


def test_single_device():
    repo, engine, connection = simulated_repository([row()])

    snapshot = repo.get_snapshot("DEV-001")

    assert snapshot.identity.device_id == "DEV-001"
    assert snapshot.telemetry.gas_level == Decimal("3")
    assert snapshot.thresholds.http_post_interval == 30
    assert snapshot.identity.product_model == "TEST-MODEL"

    connection.execute.assert_called_once_with(
        GET_QUERY,
        {"device_id": "DEV-001"},
    )


def test_missing_device():
    repo, _, _ = simulated_repository([])

    assert repo.get_snapshot("DEV-999") is None


def test_duplicate_device_rejected():
    repo, _, _ = simulated_repository([row(), row()])

    with pytest.raises(RepositoryDataError):
        repo.get_snapshot("DEV-001")


def test_wrong_identity_rejected():
    repo, _, _ = simulated_repository([row("DEV-002")])

    with pytest.raises(RepositoryDataError):
        repo.get_snapshot("DEV-001")


def test_missing_telemetry_preserved():
    data = row()
    data["telemetry_id"] = None

    repo, _, _ = simulated_repository([data])

    assert repo.get_snapshot("DEV-001").telemetry is None


def test_missing_configuration_preserved():
    data = row()
    data["analog_id"] = None
    data["slave_id"] = None
    data["home_id"] = None

    repo, _, _ = simulated_repository([data])

    snapshot = repo.get_snapshot("DEV-001")

    assert snapshot.thresholds is None
    assert snapshot.identity.product_model is None


def test_partial_configuration_preserved():
    data = row()
    data["analog_id"] = None

    repo, _, _ = simulated_repository([data])

    snapshot = repo.get_snapshot("DEV-001")

    assert snapshot.thresholds.ang3_lower_limit is None
    assert snapshot.thresholds.http_post_interval == 30


@pytest.mark.parametrize(
    "column",
    ["telemetry_id", "analog_id", "slave_id", "home_id"],
)
def test_mismatched_join_identity_rejected(column):
    data = row()
    data[column] = "DEV-002"

    repo, _, _ = simulated_repository([data])

    with pytest.raises(RepositoryDataError):
        repo.get_snapshot("DEV-001")


def test_timestamp_normalized():
    repo, _, _ = simulated_repository([row()])

    timestamp = repo.get_snapshot("DEV-001").telemetry.log_time

    assert timestamp == datetime(
        2026, 1, 1, tzinfo=timezone.utc
    )


def test_connection_context_closed():
    repo, engine, _ = simulated_repository([row()])

    repo.get_snapshot("DEV-001")

    engine.connect.return_value.__exit__.assert_called_once()


def test_incomplete_row_rejected():
    data = row()
    del data["customer_name"]

    repo, _, _ = simulated_repository([data])

    with pytest.raises(RepositoryDataError):
        repo.get_snapshot("DEV-001")


def test_invalid_identity_no_connection():
    repo, engine, _ = simulated_repository([])

    with pytest.raises(ValueError):
        repo.get_snapshot("")

    engine.connect.assert_not_called()
