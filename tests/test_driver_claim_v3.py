"""Database-free transaction failure tests for Driver Claim V3."""

import importlib.util
from pathlib import Path

import pytest

from services.driver_claim_v3 import claim_gas_task, ClaimRejected


# Reuse the previously verified fake connection implementation.
test_path = Path(__file__).with_name("test_driver_claim_v2.py")
spec = importlib.util.spec_from_file_location(
    "getman_driver_claim_v2_fakes", test_path
)
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CheckedConnection(module.FakeConnection):
    def __init__(self, fail_operation=None):
        super().__init__()
        self.fail_operation = fail_operation

    def execute(self, statement, params=None):
        sql = str(statement)
        result = super().execute(statement, params)

        normalized = " ".join(sql.upper().split())

        if (
            "UPDATE TASK_OFFERS" in normalized
            and "SET STATUS = 'ACCEPTED'" in normalized
        ):
            operation = "offer"
        elif "UPDATE WORKERS" in normalized:
            operation = "worker"
        elif "UPDATE TASKS" in normalized:
            operation = "task"
        else:
            operation = None

        result.rowcount = (
            0 if operation == self.fail_operation else 1
        )
        return result


class CheckedTransaction:
    def __init__(self, engine):
        self.engine = engine

    def __enter__(self):
        return self.engine.connection

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.engine.committed = True
        else:
            self.engine.rolled_back = True
        return False


class CheckedEngine:
    def __init__(self, fail_operation=None):
        self.connection = CheckedConnection(fail_operation)
        self.committed = False
        self.rolled_back = False

    def begin(self):
        return CheckedTransaction(self)


@pytest.mark.parametrize(
    "operation",
    ["offer", "worker", "task"],
)
def test_failed_update_aborts_transaction(operation):
    engine = CheckedEngine(fail_operation=operation)

    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 10, 50)

    assert engine.rolled_back
    assert not engine.committed


def test_successful_updates_commit():
    engine = CheckedEngine()

    assignment_id = claim_gas_task(engine, 10, 50)

    assert assignment_id == 900
    assert engine.committed
    assert not engine.rolled_back


def test_rejected_award_aborts_transaction():
    engine = CheckedEngine()
    engine.connection.overrides["award"] = None

    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 10, 50)

    assert engine.rolled_back
    assert not engine.committed
