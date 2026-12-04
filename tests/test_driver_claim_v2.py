import pytest

from services.driver_claim_v2 import (
    claim_gas_task,
    ClaimRejected,
)


VALID_TASK = {
    "id": 10,
    "auction_id": 20,
    "award_id": 30,
    "vendor_id": 40,
    "task_type": "GAS_FILLING",
    "status": "OFFERED",
}

VALID_WORKER = {
    "id": 50,
    "worker_type": "DRIVER",
    "approval_status": "APPROVED",
    "availability_status": "AVAILABLE",
}


class FakeResult:
    def __init__(self, value=None, lastrowid=None):
        self.value = value
        self.lastrowid = lastrowid

    def mappings(self):
        return self

    def first(self):
        return self.value


class FakeConnection:
    def __init__(self, overrides=None):
        self.overrides = overrides or {}
        self.executed = []

    def execute(self, statement, params=None):
        sql = str(statement)
        self.executed.append((sql, params))

        if "FROM tasks" in sql:
            return FakeResult(
                self.overrides.get("task", VALID_TASK)
            )

        if "FROM auction_awards" in sql:
            return FakeResult(
                self.overrides.get("award", (30,))
            )

        if "FROM workers" in sql:
            return FakeResult(
                self.overrides.get("worker", VALID_WORKER)
            )

        if "FROM vendor_workers" in sql:
            return FakeResult(
                self.overrides.get("membership", (1,))
            )

        if "FROM task_offers" in sql:
            return FakeResult(
                self.overrides.get("offer", (100,))
            )

        if "FROM task_assignments" in sql:
            return FakeResult(
                self.overrides.get("active", None)
            )

        if "INSERT INTO task_assignments" in sql:
            return FakeResult(lastrowid=900)

        return FakeResult()


class FakeTransaction:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self.connection

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeEngine:
    def __init__(self, overrides=None):
        self.connection = FakeConnection(overrides)

    def begin(self):
        return FakeTransaction(self.connection)


def test_successful_claim():
    engine = FakeEngine()

    assignment_id = claim_gas_task(engine, 10, 50)

    assert assignment_id == 900

    statements = [
        sql for sql, _ in engine.connection.executed
    ]

    assert any(
        "INSERT INTO task_assignments" in sql
        for sql in statements
    )

    assert any(
        "UPDATE tasks" in sql
        for sql in statements
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"task": None},
        {"task": {**VALID_TASK, "status": "ASSIGNED"}},
        {"award": None},
        {"worker": None},
        {"worker": {
            **VALID_WORKER,
            "availability_status": "BUSY"
        }},
        {"membership": None},
        {"offer": None},
        {"active": (700,)},
    ],
)
def test_rejected_claims(overrides):
    engine = FakeEngine(overrides)

    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 10, 50)

    statements = [
        sql for sql, _ in engine.connection.executed
    ]

    assert not any(
        "INSERT INTO task_assignments" in sql
        for sql in statements
    )
