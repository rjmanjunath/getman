"""Renewal historical identity discovery, offline candidate.

All returned identities are untrusted discovery hints.
Historical workers need not retain active vendor membership.
"""
from services.driver_claim_history_locator_v6_candidate import HistoryLocator
from services.transaction_lock_order_v4_candidate import number

class RenewalHistoryDiscoveryDenied(RuntimeError): pass

def require(condition):
    if condition is not True:
        raise RenewalHistoryDiscoveryDenied("Invalid historical identity")

SQL=("SELECT id, user_id, worker_type "
     "FROM workers WHERE id=%s")

class RenewalHistoryLocator:
    def __init__(self,cursor):
        self.cursor=cursor

    def discover(self,task_id,driver_id):
        number(task_id); number(driver_id)
        history=dict(HistoryLocator(self.cursor).discover(task_id,driver_id))
        require(history["task_id"]==task_id)
        require(history["driver_worker_id"]==driver_id)
        worker_ids=history["worker_ids"]
        require(type(worker_ids) in (tuple,list))
        ids=tuple(sorted(number(w) for w in worker_ids))
        require(len(ids)==len(set(ids)))
        require(driver_id in ids)
        workers=[]
        users=set()
        for wid in ids:
            self.cursor.execute(SQL,(wid,))
            rows=self.cursor.fetchall()
            require(type(rows) in (tuple,list) and len(rows)==1)
            row=rows[0]
            require(type(row) is dict)
            require(set(row)=={"id","user_id","worker_type"})
            require(number(row["id"])==wid)
            uid=number(row["user_id"])
            require(uid not in users)
            require(row["worker_type"]=="DRIVER")
            users.add(uid)
            workers.append(dict(row))
        return dict(
            history=history,
            worker_ids=ids,
            user_ids=tuple(sorted(users)),
            workers=tuple(workers)
        )
