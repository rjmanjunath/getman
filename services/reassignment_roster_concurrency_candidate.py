"""Roster concurrency guard; requires locked worker gates and READ COMMITTED."""
from services.transaction_lock_order_v4_candidate import number

class RosterConcurrencyDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise RosterConcurrencyDenied("Driver assignment inconsistency")

SQL=("SELECT id, task_id, worker_id, status FROM task_assignments "
     "WHERE worker_id=%s AND status=%s ORDER BY id")

def verify_roster_concurrency(cursor,roster):
    require(type(roster) in (list,tuple))
    seen=set()
    for entry in roster:
        worker=entry["worker"]
        wid=number(worker["id"])
        require(wid not in seen)
        seen.add(wid)
        availability=worker["availability_status"]
        require(availability in ("AVAILABLE","OFFLINE","BUSY"))
        cursor.execute(SQL,(wid,"ACTIVE"))
        rows=cursor.fetchall()
        require(type(rows) in (list,tuple) and len(rows)<=1)
        for row in rows:
            require(type(row) is dict)
            number(row["id"]); number(row["task_id"])
            require(number(row["worker_id"])==wid)
            require(row["status"]=="ACTIVE")
            require(availability=="BUSY")
    return True
