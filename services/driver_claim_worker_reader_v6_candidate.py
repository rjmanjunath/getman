"""Offline worker and assignment locking candidate.

Requires transaction-owned dictionary cursor.
Earlier identity and resource locks must already be held.
Historical worker locators require completeness verification.
"""
from services.task_worker_identity_candidate import (
    verify_actor_worker, verify_worker
)
from services.task_assignment_evidence_candidate import (
    verify_assignments
)

class WorkerReadDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise WorkerReadDenied("Invalid locked worker evidence")

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

class LockedWorkerReader:
    def __init__(self, cursor):
        self.cursor = cursor

    def rows(self, sql, params):
        self.cursor.execute(sql, params)
        rows = self.cursor.fetchall()
        require(type(rows) in (list, tuple))
        require(all(type(row) is dict for row in rows))
        return [dict(row) for row in rows]

    def one(self, sql, params):
        rows = self.rows(sql, params)
        require(len(rows) == 1)
        return rows[0]

    def load(self, actor_user_id, driver_id, vendor_id,
             task_id, membership_id, worker_ids, account):

        for value in (
            actor_user_id, driver_id, vendor_id,
            task_id, membership_id,
        ):
            require(valid_id(value))

        require(type(worker_ids) in (list, tuple))
        require(all(valid_id(x) for x in worker_ids))
        require(len(worker_ids) == len(set(worker_ids)))
        require(driver_id in worker_ids)

        require(type(account) is dict)
        require(account.get("user_id") == actor_user_id)
        require(account.get("id") == actor_user_id)

        workers = []

        for worker_id in sorted(worker_ids):
            row = self.one(
                "SELECT id, user_id, worker_type, "
                "approval_status, availability_status "
                "FROM workers WHERE id=%s FOR UPDATE",
                (worker_id,),
            )

            require(valid_id(row.get("id")))
            require(row["id"] == worker_id)
            workers.append(row)

        worker = next(
            row for row in workers
            if row["id"] == driver_id
        )

        membership = self.one(
            "SELECT id, vendor_id, worker_id, status "
            "FROM vendor_workers "
            "WHERE id=%s FOR UPDATE",
            (membership_id,),
        )

        require(valid_id(membership.get("id")))
        require(membership["id"] == membership_id)

        verify_actor_worker(
            actor_user_id, "DRIVER", worker
        )

        evidence = verify_worker(
            driver_id, vendor_id, "DRIVER",
            worker, account, membership
        )

        require(evidence.get("worker_eligible") is True)
        require(evidence.get(
            "winning_vendor_membership") is True)

        return dict(
            worker=worker,
            membership=membership,
            workers=workers,
        )

    def load_assignments(self, task_id, driver_id,
                         assignment_ids):

        require(valid_id(task_id))
        require(valid_id(driver_id))
        require(type(assignment_ids) in (list, tuple))
        require(all(valid_id(x) for x in assignment_ids))
        require(len(assignment_ids) ==
                len(set(assignment_ids)))

        locked = []

        for assignment_id in sorted(assignment_ids):
            row = self.one(
                "SELECT id, task_id, worker_id, "
                "assignment_method, status, "
                "assigned_by_user_id, assigned_at, "
                "ended_at, end_reason "
                "FROM task_assignments "
                "WHERE id=%s FOR UPDATE",
                (assignment_id,),
            )

            require(valid_id(row.get("id")))
            require(row["id"] == assignment_id)
            locked.append(row)

        current = self.rows(
            "SELECT id FROM task_assignments "
            "WHERE task_id=%s OR "
            "(worker_id=%s AND status='ACTIVE') "
            "ORDER BY id FOR UPDATE",
            (task_id, driver_id),
        )

        current_ids = [row.get("id") for row in current]

        require(all(valid_id(x) for x in current_ids))
        require(len(current_ids) == len(set(current_ids)))
        require(set(current_ids) == set(assignment_ids))

        assignments = [
            row for row in locked
            if row["task_id"] == task_id
        ]

        evidence = verify_assignments(
            task_id, driver_id,
            "GAS_FILLING", assignments
        )

        task_active = evidence.get("active_assignment")
        require(type(task_active) is bool)

        driver_active = any(
            row["worker_id"] == driver_id
            and row["status"] == "ACTIVE"
            for row in locked
        )

        require(task_active is False)
        require(driver_active is False)

        return dict(
            assignments=assignments,
            concurrency=dict(
                task_id=task_id,
                driver_worker_id=driver_id,
                task_assignment_check_verified=True,
                driver_assignment_check_verified=True,
                task_has_active_assignment=False,
                driver_has_active_assignment=False,
            ),
        )
