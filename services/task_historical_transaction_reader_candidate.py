"""Transaction-scoped historical receipt retrieval candidate.

Requires trusted transaction context and repository-wide parent
locking discipline. Does not promote historical provenance.
"""

from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.task_historical_locked_receipt_reader_candidate import LockedReceiptReader
from services.transaction_lock_order_v4_candidate import number

class HistoricalTransactionDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise HistoricalTransactionDenied("Historical transaction rejected")

def one(cursor,sql,params):
    cursor.execute(sql,params)
    rows=cursor.fetchall()
    require(type(rows) in (tuple,list) and len(rows)==1)
    require(type(rows[0]) is dict)
    return dict(rows[0])

def discover_grants(cursor,task_id):
    cursor.execute(
        "SELECT id FROM task_reassignment_authorizations "
        "WHERE task_id=%s ORDER BY id",(task_id,))
    rows=cursor.fetchall()
    require(type(rows) in (tuple,list))
    ids=[]
    for row in rows:
        require(type(row) is dict and set(row)=={"id"})
        ids.append(number(row["id"]))
    require(ids==sorted(set(ids)))
    return tuple(ids)

def load_history(context,task_id,now):
    require(type(context) is TransactionContextV2)
    context.require_active()
    number(task_id)
    cursor=context.cursor
    task=one(cursor,"SELECT id FROM tasks WHERE id=%s FOR UPDATE",
             (task_id,))
    require(set(task)=={"id"} and number(task["id"])==task_id)
    ids=discover_grants(cursor,task_id)
    grants=[]
    for identity in ids:
        grant=one(cursor,
            "SELECT id, task_id, vendor_id, driver_worker_id, "
            "cancellation_id, authorized_by_user_id, authorized_by_role, "
            "offer_generation, request_id, request_fingerprint, reason, "
            "status, authorized_at, expires_at, closed_at, "
            "consumed_assignment_id "
            "FROM task_reassignment_authorizations "
            "WHERE id=%s FOR UPDATE",(identity,))
        require(number(grant["id"])==identity)
        require(number(grant["task_id"])==task_id)
        grants.append(grant)
    require(discover_grants(cursor,task_id)==ids)
    reader=LockedReceiptReader(cursor)
    receipts=reader.load(task_id,grants,reader.discover(task_id),now)
    require(discover_grants(cursor,task_id)==ids)
    context.require_active()
    return {"authorizations":tuple(grants),"receipts":receipts}
