from datetime import timezone
from unittest.mock import MagicMock

import pytest

from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from test_data_logger_mysql_repository import (
    row,
    simulated_repository,
)

from backend.integrations.data_logger.mysql_repository import (
    MySQLDeviceRepository,
    GET_QUERY,
    FIRST_PAGE_QUERY,
    NEXT_PAGE_QUERY,
)

from backend.integrations.data_logger.repository import (
    RepositoryDataError,
    RepositoryUnavailable,
)


def test_empty_page():
    repo, _, _ = simulated_repository([])

    page = repo.list_snapshots()

    assert page.items == ()
    assert page.next_cursor is None


def test_first_page():
    repo, _, connection = simulated_repository([
        row("DEV-001"),
        row("DEV-002"),
        row("DEV-003"),
    ])

    page = repo.list_snapshots(limit=2)

    assert len(page.items) == 2
    assert page.next_cursor == "DEV-002"

    connection.execute.assert_called_once_with(
        FIRST_PAGE_QUERY,
        {"fetch_limit": 3},
    )


def test_next_page():
    repo, _, connection = simulated_repository([
        row("DEV-003"),
    ])

    page = repo.list_snapshots(
        limit=2,
        after_device_id="DEV-002",
    )

    assert len(page.items) == 1
    assert page.next_cursor is None

    connection.execute.assert_called_once_with(
        NEXT_PAGE_QUERY,
        {
            "fetch_limit": 3,
            "after_device_id": "DEV-002",
        },
    )


def test_exact_page_boundary():
    repo, _, _ = simulated_repository([
        row("DEV-001"),
        row("DEV-002"),
    ])

    assert repo.list_snapshots(limit=2).next_cursor is None


def test_unordered_rows_rejected():
    repo, _, _ = simulated_repository([
        row("DEV-002"),
        row("DEV-001"),
    ])

    with pytest.raises(RepositoryDataError):
        repo.list_snapshots()


def test_duplicate_rows_rejected():
    repo, _, _ = simulated_repository([row(), row()])

    with pytest.raises(RepositoryDataError):
        repo.list_snapshots()


def test_cursor_boundary_rejected():
    repo, _, _ = simulated_repository([row()])

    with pytest.raises(RepositoryDataError):
        repo.list_snapshots(after_device_id="DEV-001")


def test_result_size_bounded():
    repo, _, _ = simulated_repository([
        row("DEV-001"),
        row("DEV-002"),
        row("DEV-003"),
    ])

    with pytest.raises(RepositoryDataError):
        repo.list_snapshots(limit=1)


def test_maximum_page_size():
    rows = [
        row(f"DEV-{i:04d}")
        for i in range(201)
    ]

    repo, _, connection = simulated_repository(rows)

    page = repo.list_snapshots(limit=200)

    assert len(page.items) == 200
    assert page.next_cursor == "DEV-0199"

    connection.execute.assert_called_once_with(
        FIRST_PAGE_QUERY,
        {"fetch_limit": 201},
    )


@pytest.mark.parametrize(
    "limit", [0, -1, 201, True, "50"]
)
def test_invalid_limit_no_connection(limit):
    repo, engine, _ = simulated_repository([])

    with pytest.raises(ValueError):
        repo.list_snapshots(limit=limit)

    engine.connect.assert_not_called()


@pytest.mark.parametrize(
    "cursor", ["", " ", "X" * 46, 123]
)
def test_invalid_cursor_no_connection(cursor):
    repo, engine, _ = simulated_repository([])

    with pytest.raises(ValueError):
        repo.list_snapshots(after_device_id=cursor)

    engine.connect.assert_not_called()


def test_parameter_binding():
    repo, _, connection = simulated_repository([])

    value = "DEV-001' OR '1'='1"

    repo.get_snapshot(value)

    statement, parameters = connection.execute.call_args.args

    assert value not in str(statement)
    assert parameters["device_id"] == value


def test_cursor_parameter_binding():
    repo, _, connection = simulated_repository([])

    value = "DEV-001' OR '1'='1"

    repo.list_snapshots(after_device_id=value)

    statement, parameters = connection.execute.call_args.args

    assert value not in str(statement)
    assert parameters["after_device_id"] == value


def test_connection_failure_sanitized():
    repo, engine, _ = simulated_repository([])

    engine.connect.side_effect = SQLAlchemyError(
        "SIMULATED-SECRET"
    )

    with pytest.raises(RepositoryUnavailable) as error:
        repo.get_snapshot("DEV-001")

    assert "SIMULATED-SECRET" not in str(error.value)


def test_query_failure_sanitized():
    repo, engine, connection = simulated_repository([])

    connection.execute.side_effect = SQLAlchemyError(
        "SIMULATED-SECRET"
    )

    with pytest.raises(RepositoryUnavailable) as error:
        repo.list_snapshots()

    assert "SIMULATED-SECRET" not in str(error.value)

    engine.connect.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize(
    "statement",
    [GET_QUERY, FIRST_PAGE_QUERY, NEXT_PAGE_QUERY],
)
def test_query_allowlist(statement):
    sql = str(statement).lower()

    assert sql.strip().startswith("select")
    assert "select *" not in sql
    assert "device_password" not in sql
    assert "config_password" not in sql
    assert "session_id" not in sql
    assert "control_data" not in sql
    assert "for update" not in sql
    assert sql.count("left join") == 4
    assert "limit" in sql


@pytest.mark.parametrize(
    "driver,host,database",
    [
        ("mysql+pymysql", "127.0.0.1", "gasman"),
        ("mysql+pymysql", "127.0.0.1", "getman_dev"),
        ("mysql+pymysql", "192.0.2.10", "data_logger"),
        ("mysql+mysqlconnector", "127.0.0.1", "data_logger"),
    ],
)
def test_wrong_engine_rejected(driver, host, database):
    engine = MagicMock()

    engine.url = URL.create(
        driver,
        host=host,
        database=database,
    )

    with pytest.raises(ValueError):
        MySQLDeviceRepository(
            engine,
            source_timezone=timezone.utc,
        )

    engine.connect.assert_not_called()


def test_missing_timezone_rejected():
    _, engine, _ = simulated_repository([])

    with pytest.raises(ValueError):
        MySQLDeviceRepository(
            engine,
            source_timezone=None,
        )

    engine.connect.assert_not_called()
