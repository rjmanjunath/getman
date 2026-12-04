"""Transaction-owned claim SQL acquisition foundation.

Internal repository component. Caller must enforce the complete
V4 lock plan and parent serialization gates.
"""

from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.transaction_lock_order_v4_candidate import number, ascii_id
from services.task_historical_locked_receipt_reader_candidate import LOCK_SQL

class ClaimSQLAcquisitionDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise ClaimSQLAcquisitionDenied("SQL acquisition rejected")

class ClaimSQLAcquisition:
    def __init__(self,context,task_id,actor_user_id):
        require(type(context) is TransactionContextV2)
        context.require_active()
        self._context=context
        self._task_id=number(task_id)
        self._actor=number(actor_user_id)

    def _read(self,sql,params,optional=False):
        self._context.require_active()
        cursor=self._context.cursor
        cursor.execute(sql,params)
        rows=cursor.fetchall()
        self._context.require_active()
        require(type(rows) in (list,tuple))
        if optional and len(rows)==0:
            return {}
        require(len(rows)==1 and type(rows[0]) is dict)
        require(bool(rows[0]))

        # All queries use fixed, explicit column projections.
        require(sql.startswith("SELECT "))
        projection,separator,_=sql[7:].partition(" FROM ")
        require(separator==" FROM ")
        columns=tuple(x.strip() for x in projection.split(","))
        require(bool(columns))
        require(all(x.isidentifier() and x.isascii() for x in columns))
        require(len(columns)==len(set(columns)))
        require(set(rows[0])==set(columns))

        return dict(rows[0])

    def acquire(self,resource,identity,qualifier=None):
        number(identity)

        if resource=="AUTHORIZATION":
            require(qualifier is None)
            row=self._read(
                "SELECT id, task_id, vendor_id, driver_worker_id, "
                "cancellation_id, authorized_by_user_id, authorized_by_role, "
                "offer_generation, request_id, request_fingerprint, reason, "
                "status, authorized_at, expires_at, closed_at, consumed_assignment_id "
                "FROM task_reassignment_authorizations WHERE id=%s FOR UPDATE",
                (identity,))
            require(number(row["id"])==identity)

        elif resource=="AUTHORITY_EVIDENCE":
            require(qualifier is None)
            row=self._read(LOCK_SQL,(identity,))
            require(number(row["evidence_id"])==identity)

        elif resource=="IDEMPOTENCY":
            require(identity==self._actor)
            ascii_id(qualifier)
            row=self._read(
                "SELECT actor_user_id, request_id, operation, "
                "fingerprint, task_id, driver_worker_id, "
                "offer_id, offer_generation, assignment_id, status, committed_at "
                "FROM driver_claim_receipts "
                "WHERE actor_user_id=%s AND request_id=%s FOR UPDATE",
                (identity,qualifier),optional=True)
            if not row:
                return {}
            require(number(row["actor_user_id"])==identity)
            require(type(row["request_id"]) is str)
            require(row["request_id"]==qualifier)
            return row

        else:
            raise ClaimSQLAcquisitionDenied("Unsupported resource")

        require(number(row["task_id"])==self._task_id)
        return row
