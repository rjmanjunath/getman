"""Candidate receipt reader for an externally managed transaction.

Requires READ COMMITTED and an already locked task parent.
All receipt writers must obey the same parent locking protocol.
Does not establish or certify those prerequisites itself.
"""

from services.task_historical_receipt_contract_candidate import (
    validate_receipt_set,
)
from services.task_historical_authority_binding_candidate import valid_id
from services.reassignment_authority_receipt_writer_candidate import COLUMNS

class LockedReceiptReadDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise LockedReceiptReadDenied("Locked receipt read rejected")

TABLE = "task_reassignment_authority_evidence"
FIELDS = ("evidence_id",) + tuple(COLUMNS)

DISCOVER_SQL = (
    "SELECT evidence_id FROM " + TABLE +
    " WHERE task_id = %s ORDER BY evidence_id"
)

LOCK_SQL = (
    "SELECT " + ", ".join(FIELDS) + " FROM " + TABLE +
    " WHERE evidence_id = %s FOR UPDATE"
)

def validate_ids(ids):
    require(type(ids) in (list, tuple))
    require(all(valid_id(i) for i in ids))
    require(len(ids) == len(set(ids)))
    return tuple(sorted(ids))

class LockedReceiptReader:
    def __init__(self, cursor):
        self.cursor = cursor

    def discover(self, task_id):
        require(valid_id(task_id))
        self.cursor.execute(DISCOVER_SQL, (task_id,))
        rows = self.cursor.fetchall()
        require(type(rows) in (list, tuple))
        ids = []
        for row in rows:
            require(type(row) is dict)
            require(set(row) == {"evidence_id"})
            ids.append(row["evidence_id"])
        return validate_ids(ids)

    def load(self, task_id, grants, discovered_ids, now):
        require(valid_id(task_id))
        ids = validate_ids(discovered_ids)
        require(self.discover(task_id) == ids)
        rows = []
        for eid in ids:
            self.cursor.execute(LOCK_SQL, (eid,))
            found = self.cursor.fetchall()
            require(type(found) in (list, tuple))
            require(len(found) == 1)
            row = found[0]
            require(type(row) is dict)
            require(set(row) == set(FIELDS))
            require(valid_id(row["evidence_id"]))
            require(row["evidence_id"] == eid)
            require(valid_id(row["task_id"]))
            require(row["task_id"] == task_id)
            rows.append(dict(row))
        require(self.discover(task_id) == ids)
        return validate_receipt_set(task_id, grants, rows, now)
