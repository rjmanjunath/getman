"""Restricted repository primary-key lock operations.

Requires an externally managed transaction and dictionary cursor.
Does not establish isolation or committed historical provenance.
"""

from types import MappingProxyType
from services.transaction_lock_progress_candidate import LockProgress
from services.transaction_lock_order_v4_candidate import number

class PrimaryLockDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise PrimaryLockDenied("Primary-key lock rejected")

LOCK_SQL = MappingProxyType({
    "TASK": (
        "SELECT id FROM tasks WHERE id=%s FOR UPDATE",
        "id",
    ),
    "AUTHORIZATION": (
        "SELECT id, task_id FROM task_reassignment_authorizations "
        "WHERE id=%s FOR UPDATE",
        "id",
    ),
    "AUTHORITY_EVIDENCE": (
        "SELECT evidence_id, task_id "
        "FROM task_reassignment_authority_evidence "
        "WHERE evidence_id=%s FOR UPDATE",
        "evidence_id",
    ),
})

class PrimaryLockRepository:
    def __init__(self, cursor, plan, task_id):
        self._cursor = cursor
        self._progress = LockProgress(plan)
        self._task_id = number(task_id)

    def acquire(self, resource, identity):
        def operation():
            require(resource in LOCK_SQL)
            number(identity)
            sql, key = LOCK_SQL[resource]

            if resource == "TASK":
                require(identity == self._task_id)

            self._cursor.execute(sql, (identity,))
            rows = self._cursor.fetchall()
            require(type(rows) in (list, tuple))
            require(len(rows) == 1)
            require(type(rows[0]) is dict)
            row = dict(rows[0])

            expected = {key}
            if resource != "TASK":
                expected.add("task_id")

            require(set(row) == expected)
            require(number(row[key]) == identity)

            if resource != "TASK":
                require(number(row["task_id"]) == self._task_id)

            return row

        if resource != "TASK":
            self._progress.require_acquired("TASK", self._task_id)

        return self._progress.acquire(
            resource, identity, None, operation
        )

    def require_complete(self):
        return self._progress.require_complete()

    def close(self):
        self._progress.close()
