"""Isolated tests for public ID persistence V1."""

from datetime import datetime, timezone

import pytest

from services.public_id_persistence_v1 import (
    PublicIDPersistenceError,
    assign_public_id,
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
        self.statements.append(sql)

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


def make_row(public_id=None):
    return {
        "id": 125,
        "created_at": datetime(2026, 11, 23, tzinfo=timezone.utc),
        "public_id": public_id,
    }


def test_assign_public_id():
    engine = FakeEngine(FakeConnection(make_row()))
    result = assign_public_id(engine, "tasks", "gas_task", 125)

    assert result == "GAS-20261123-000125"
    assert engine.committed
    assert not engine.rolled_back


def test_existing_public_id_is_unchanged():
    engine = FakeEngine(
        FakeConnection(make_row("GAS-20261123-000125"))
    )

    result = assign_public_id(engine, "tasks", "gas_task", 125)

    assert result == "GAS-20261123-000125"
    assert not any(
        sql.lstrip().upper().startswith("UPDATE")
        for sql in engine.conn.statements
    )


def test_update_failure_rolls_back_in_fake_engine():
    engine = FakeEngine(
        FakeConnection(make_row(), update_count=0)
    )

    with pytest.raises(PublicIDPersistenceError):
        assign_public_id(engine, "tasks", "gas_task", 125)

    assert engine.rolled_back
    assert not engine.committed


@pytest.mark.parametrize(
    "table,record_type",
    [
        ("users", "vendor"),
        ("tasks", "driver"),
        ("vendors", "gas_task"),
    ],
)
def test_invalid_table_type_rejected(table, record_type):
    engine = FakeEngine(FakeConnection(make_row()))

    with pytest.raises(PublicIDPersistenceError):
        assign_public_id(engine, table, record_type, 125)
