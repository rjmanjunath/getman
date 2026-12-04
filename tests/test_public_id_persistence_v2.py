"""Isolated tests for GETMAN V1 public ID persistence V2."""

from datetime import datetime, timezone

import pytest

from services.public_id_persistence_v2 import (
    PublicIDPersistenceError,
    assign_public_id,
    assign_public_id_in_transaction,
)


class FakeResult:
    def __init__(self, row=None, rowcount=1):
        self.row = row
        self.rowcount = rowcount

    def mappings(self):
        return self

    def first(self):
        return self.row


class FakeConnection:
    def __init__(self, row, update_count=1):
        self.row = row
        self.update_count = update_count
        self.statements = []

    def execute(self, statement, params):
        sql = str(statement)
        self.statements.append((sql, params))

        if sql.lstrip().upper().startswith("SELECT"):
            return FakeResult(self.row)

        if sql.lstrip().upper().startswith("UPDATE"):
            return FakeResult(rowcount=self.update_count)

        raise AssertionError("Unexpected SQL.")


class FakeEngine:
    def __init__(self, conn):
        self.conn = conn
        self.committed = False
        self.rolled_back = False

    def begin(self):
        engine = self

        class Transaction:
            def __enter__(self):
                return engine.conn

            def __exit__(self, exc_type, exc, tb):
                if exc_type is None:
                    engine.committed = True
                else:
                    engine.rolled_back = True
                return False

        return Transaction()


def make_row(**overrides):
    row = {
        "id": 125,
        "created_at": datetime(
            2026, 11, 23, tzinfo=timezone.utc
        ),
        "public_id": None,
    }
    row.update(overrides)
    return row


@pytest.mark.parametrize(
    "table,extra,expected",
    [
        ("vendors", {}, "VEN-20261123-000125"),
        ("workers", {"worker_type": "DRIVER"},
         "DRV-20261123-000125"),
        ("workers", {"worker_type": "TECHNICIAN"},
         "TEC-20261123-000125"),
        ("auctions", {}, "AUC-20261123-000125"),
        ("tasks", {"task_type": "GAS_FILLING"},
         "GAS-20261123-000125"),
        ("tasks", {"task_type": "SERVICE"},
         "SRV-20261123-000125"),
    ],
)
def test_stored_type_drives_public_id(table, extra, expected):
    conn = FakeConnection(make_row(**extra))
    assert assign_public_id_in_transaction(
        conn, table, 125
    ) == expected


def test_existing_correct_id_is_immutable():
    conn = FakeConnection(make_row(
        task_type="GAS_FILLING",
        public_id="GAS-20261123-000125",
    ))
    result = assign_public_id_in_transaction(
        conn, "tasks", 125
    )
    assert result == "GAS-20261123-000125"
    assert len(conn.statements) == 1


def test_existing_incorrect_id_rejected():
    conn = FakeConnection(make_row(
        task_type="SERVICE",
        public_id="GAS-20261123-000125",
    ))
    with pytest.raises(PublicIDPersistenceError):
        assign_public_id_in_transaction(
            conn, "tasks", 125
        )


@pytest.mark.parametrize(
    "table,extra",
    [
        ("workers", {"worker_type": "UNKNOWN"}),
        ("tasks", {"task_type": "UNKNOWN"}),
    ],
)
def test_invalid_stored_type_rejected(table, extra):
    conn = FakeConnection(make_row(**extra))
    with pytest.raises(PublicIDPersistenceError):
        assign_public_id_in_transaction(conn, table, 125)


def test_missing_record_rejected():
    conn = FakeConnection(None)
    with pytest.raises(PublicIDPersistenceError):
        assign_public_id_in_transaction(
            conn, "vendors", 125
        )


def test_update_failure_simulates_rollback():
    engine = FakeEngine(
        FakeConnection(make_row(), update_count=0)
    )
    with pytest.raises(PublicIDPersistenceError):
        assign_public_id(engine, "vendors", 125)

    assert engine.rolled_back
    assert not engine.committed


def test_standalone_transaction_simulates_commit():
    engine = FakeEngine(FakeConnection(make_row()))
    assert assign_public_id(
        engine, "vendors", 125
    ) == "VEN-20261123-000125"
    assert engine.committed


def test_existing_connection_does_not_start_transaction():
    conn = FakeConnection(make_row())
    assert assign_public_id_in_transaction(
        conn, "vendors", 125
    ) == "VEN-20261123-000125"


@pytest.mark.parametrize("bad_id", [0, -1, True, "125"])
def test_invalid_id_rejected(bad_id):
    conn = FakeConnection(make_row())
    with pytest.raises(PublicIDPersistenceError):
        assign_public_id_in_transaction(
            conn, "vendors", bad_id
        )


def test_unsupported_table_rejected():
    conn = FakeConnection(make_row())
    with pytest.raises(PublicIDPersistenceError):
        assign_public_id_in_transaction(
            conn, "users", 125
        )
