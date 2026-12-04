"""Behavioral simulations for GETMAN Driver Claim V5.

No real database is used. These tests cannot prove concurrency safety.
"""

import pytest

from services.driver_claim_v5 import ClaimRejected, claim_gas_task


class FakeResult:
    def __init__(self, row=None, rowcount=1, lastrowid=None):
        self.row = row
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def mappings(self):
        return self

    def first(self):
        return self.row


class FakeConnection:
    def __init__(self, vendor_status="APPROVED",
                 task_status="OFFERED", task_vendor_id=7,
                 worker_status="APPROVED",
                 worker_availability="AVAILABLE",
                 award_valid=True, membership_valid=True,
                 offer_valid=True, active_assignment=False,
                 update_failure=None):
        self.vendor_status = vendor_status
        self.task_status = task_status
        self.task_vendor_id = task_vendor_id
        self.worker_status = worker_status
        self.worker_availability = worker_availability
        self.award_valid = award_valid
        self.membership_valid = membership_valid
        self.offer_valid = offer_valid
        self.active_assignment = active_assignment
        self.update_failure = update_failure
        self.statements = []

    def execute(self, statement, params):
        sql = " ".join(str(statement).split())
        self.statements.append(sql)

        if sql.startswith("SELECT vendor_id FROM tasks"):
            return FakeResult({"vendor_id": 7})

        if sql.startswith("SELECT id, status FROM vendors"):
            return FakeResult({
                "id": 7,
                "status": self.vendor_status,
            })

        if sql.startswith("SELECT id, auction_id, award_id"):
            return FakeResult({
                "id": 12,
                "auction_id": 4,
                "award_id": 5,
                "vendor_id": self.task_vendor_id,
                "task_type": "GAS_FILLING",
                "status": self.task_status,
            })

        if sql.startswith("SELECT a.id FROM auction_awards"):
            return FakeResult((5,) if self.award_valid else None)

        if sql.startswith("SELECT id, worker_type"):
            return FakeResult({
                "id": 9,
                "worker_type": "DRIVER",
                "approval_status": self.worker_status,
                "availability_status": self.worker_availability,
            })

        if sql.startswith("SELECT vw.id FROM vendor_workers"):
            return FakeResult((3,) if self.membership_valid else None)

        if sql.startswith("SELECT id FROM task_offers"):
            return FakeResult((20,) if self.offer_valid else None)

        if sql.startswith("SELECT id FROM task_assignments"):
            return FakeResult((30,) if self.active_assignment else None)

        if sql.startswith("INSERT INTO task_assignments"):
            return FakeResult(lastrowid=101)

        if sql.startswith("UPDATE task_offers SET status = 'ACCEPTED'"):
            count = 0 if self.update_failure == "offer" else 1
            return FakeResult(rowcount=count)

        if sql.startswith("UPDATE task_offers SET status = 'REVOKED'"):
            return FakeResult(rowcount=1)

        if sql.startswith("UPDATE workers SET availability_status"):
            count = 0 if self.update_failure == "worker" else 1
            return FakeResult(rowcount=count)

        if sql.startswith("UPDATE tasks SET status"):
            count = 0 if self.update_failure == "task" else 1
            return FakeResult(rowcount=count)

        if sql.startswith("INSERT INTO task_events"):
            return FakeResult(lastrowid=201)

        raise AssertionError(f"Unexpected SQL: {sql}")


class FakeEngine:
    def __init__(self, connection):
        self.connection = connection
        self.committed = False
        self.rolled_back = False

    def begin(self):
        engine = self

        class Transaction:
            def __enter__(self):
                return engine.connection

            def __exit__(self, exc_type, exc, tb):
                if exc_type is None:
                    engine.committed = True
                else:
                    engine.rolled_back = True
                return False

        return Transaction()


def run_claim(**kwargs):
    engine = FakeEngine(FakeConnection(**kwargs))
    return engine, claim_gas_task(engine, 12, 9)


def test_successful_claim():
    engine, assignment_id = run_claim()
    assert assignment_id == 101
    assert engine.committed
    assert not engine.rolled_back


@pytest.mark.parametrize("status", [
    "SUSPENDED", "BLACKLISTED", "PENDING", "REJECTED"
])
def test_unapproved_vendor_rejected(status):
    engine = FakeEngine(FakeConnection(vendor_status=status))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)
    assert engine.rolled_back


def test_task_vendor_changed_rejected():
    engine = FakeEngine(FakeConnection(task_vendor_id=99))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)
    assert engine.rolled_back


def test_task_already_assigned_rejected():
    engine = FakeEngine(FakeConnection(task_status="ASSIGNED"))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)


def test_revoked_award_rejected():
    engine = FakeEngine(FakeConnection(award_valid=False))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)


@pytest.mark.parametrize("status", ["SUSPENDED", "REJECTED", "PENDING"])
def test_unapproved_worker_rejected(status):
    engine = FakeEngine(FakeConnection(worker_status=status))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)


def test_unavailable_worker_rejected():
    engine = FakeEngine(FakeConnection(worker_availability="BUSY"))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)


def test_inactive_membership_rejected():
    engine = FakeEngine(FakeConnection(membership_valid=False))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)


def test_missing_offer_rejected():
    engine = FakeEngine(FakeConnection(offer_valid=False))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)


def test_existing_active_assignment_rejected():
    engine = FakeEngine(FakeConnection(active_assignment=True))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)


@pytest.mark.parametrize("failure", ["offer", "worker", "task"])
def test_failed_updates_simulate_rollback(failure):
    engine = FakeEngine(FakeConnection(update_failure=failure))
    with pytest.raises(ClaimRejected):
        claim_gas_task(engine, 12, 9)
    assert engine.rolled_back
    assert not engine.committed


def test_vendor_lock_before_task_lock():
    engine, _ = run_claim()
    statements = engine.connection.statements

    vendor_index = next(
        i for i, sql in enumerate(statements)
        if "FROM vendors" in sql and "FOR UPDATE" in sql
    )
    task_index = next(
        i for i, sql in enumerate(statements)
        if "FROM tasks" in sql and "FOR UPDATE" in sql
    )

    assert vendor_index < task_index
