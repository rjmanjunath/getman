"""Offline DATA_LOGGER repository factory tests."""

from datetime import timedelta
from unittest.mock import MagicMock, patch
import socket

import pytest
from pydantic import SecretStr
from sqlalchemy.engine import Engine, URL

from backend.integrations.data_logger import mysql_factory as factory
from backend.integrations.data_logger.mysql_config import (
    DataLoggerMySQLConfig,
    DataLoggerConfigurationError,
)


@pytest.fixture(autouse=True)
def prohibit_real_connections(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Real database or network access prohibited")

    monkeypatch.setattr(Engine, "connect", blocked)
    monkeypatch.setattr(Engine, "raw_connection", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def valid_config(**overrides):
    values = {
        "enabled": True,
        "username": "synthetic_reader",
        "password": SecretStr("synthetic-test-password"),
        "source_utc_offset_minutes": 330,
    }
    values.update(overrides)
    return DataLoggerMySQLConfig(**values)


def fake_engine():
    engine = MagicMock(spec=Engine)
    engine.url = URL.create(
        "mysql+pymysql",
        username="synthetic_reader",
        host="127.0.0.1",
        database="data_logger",
    )
    return engine


@pytest.mark.parametrize("overrides", [
    {"enabled": False},
    {"username": "root"},
    {"username": "ROOT"},
    {"database": "gasman"},
    {"host": "192.0.2.1"},
    {"driver": "sqlite"},
    {"username": None},
    {"username": "   "},
    {"username": " reader "},
    {"password": None},
    {"password": SecretStr("")},
    {"source_utc_offset_minutes": None},
])
def test_invalid_configuration_rejected(overrides):
    with patch.object(factory, "create_source_engine") as builder:
        with pytest.raises(DataLoggerConfigurationError):
            factory.create_data_logger_repository(
                valid_config(**overrides)
            )

        builder.assert_not_called()


def test_invalid_configuration_type():
    with patch.object(factory, "create_source_engine") as builder:
        with pytest.raises(DataLoggerConfigurationError):
            factory.create_data_logger_repository({})

        builder.assert_not_called()


def test_valid_repository_construction():
    engine = fake_engine()
    config = valid_config()

    with patch.object(
        factory, "create_source_engine", return_value=engine
    ) as builder:
        handle = factory.create_data_logger_repository(config)

    builder.assert_called_once_with(config)
    assert isinstance(handle, factory.DataLoggerRepositoryHandle)
    assert isinstance(
        handle.repository, factory.MySQLDeviceRepository
    )
    assert handle.engine is engine
    engine.connect.assert_not_called()
    engine.raw_connection.assert_not_called()


def test_timezone_propagation():
    engine = fake_engine()

    with patch.object(
        factory, "create_source_engine", return_value=engine
    ):
        with patch.object(
            factory, "MySQLDeviceRepository"
        ) as constructor:
            factory.create_data_logger_repository(
                valid_config()
            )

    args, kwargs = constructor.call_args
    assert args == (engine,)
    assert kwargs["source_timezone"].utcoffset(None) == (
        timedelta(minutes=330)
    )


def test_handle_close_disposes_engine():
    engine = fake_engine()

    with patch.object(
        factory, "create_source_engine", return_value=engine
    ):
        handle = factory.create_data_logger_repository(
            valid_config()
        )

    handle.close()
    engine.dispose.assert_called_once_with()


def test_repository_failure_disposes_engine():
    engine = fake_engine()

    with patch.object(
        factory, "create_source_engine", return_value=engine
    ):
        with patch.object(
            factory,
            "MySQLDeviceRepository",
            side_effect=ValueError("Synthetic failure"),
        ):
            with pytest.raises(ValueError, match="Synthetic failure"):
                factory.create_data_logger_repository(
                    valid_config()
                )

    engine.dispose.assert_called_once_with()


def test_real_engine_construction_is_lazy():
    handle = factory.create_data_logger_repository(
        valid_config()
    )

    try:
        assert isinstance(handle.engine, Engine)
        assert handle.engine.url.database == "data_logger"
        assert handle.engine.url.drivername == "mysql+pymysql"
        assert handle.engine.pool.checkedout() == 0
    finally:
        handle.close()
