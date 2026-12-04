"""Post-lock assignment completeness verification.

Requires trusted completed lock acquisition, READ COMMITTED,
and shared task/worker serialization gates across all writers.
No additional locking reads or database writes.
"""
from services.transaction_cursor_lifecycle_v2_candidate import TransactionContextV2
from services.transaction_lock_order_v4_candidate import number
from services.task_assignment_evidence_candidate import verify_assignments

class ClaimConcurrencyDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise ClaimConcurrencyDenied("Concurrency evidence rejected")

def verify_concurrency(context,locked,records):
    require(type(context) is TransactionContextV2)
    context.require_active()
    task=number(records["task"]["id"])
    driver=number(records["worker"]["id"])
    plan=locked["plan"]
    rows=locked["records"]
    require(type(plan) is tuple and tuple(rows)==plan)
    require(locked["receipt_absent"] is True)
    require(("TASK",task,None) in plan)
    require(("WORKER",driver,None) in plan)
    require(rows[("TASK",task,None)]==records["task"])
    require(rows[("WORKER",driver,None)]==records["worker"])

    assignments=records["assignments"]
    acquired=[]
    for key in plan:
        if key[0]=="ASSIGNMENT":
            row=rows[key]
            require(number(row["id"])==key[1])
            require(number(row["task_id"])==task)
            acquired.append(row)
    require(acquired==assignments)

    evidence=verify_assignments(task,driver,"GAS_FILLING",assignments)
    require(evidence["active_assignment"] is False)
    expected=tuple(sorted(number(a["id"]) for a in assignments))

    cursor=context.cursor
    def read_ids(sql,params):
        context.require_active()
        cursor.execute(sql,params)
        result=cursor.fetchall()
        require(type(result) in (list,tuple))
        ids=[]
        for row in result:
            require(type(row) is dict and set(row)=={"id"})
            ids.append(number(row["id"]))
        require(len(ids)==len(set(ids)))
        context.require_active()
        return tuple(sorted(ids))

    current=read_ids(
        "SELECT id FROM task_assignments "
        "WHERE task_id=%s ORDER BY id",(task,))
    require(current==expected)

    active=read_ids(
        "SELECT id FROM task_assignments "
        "WHERE worker_id=%s AND status=%s ORDER BY id",
        (driver,"ACTIVE"))
    require(active==())

    return dict(
        task_id=task,
        driver_worker_id=driver,
        task_assignment_check_verified=True,
        driver_assignment_check_verified=True,
        task_has_active_assignment=False,
        driver_has_active_assignment=False,
    )
