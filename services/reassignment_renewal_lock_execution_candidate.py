"""Offline renewal lock execution coordinator."""
from copy import deepcopy
from services.transaction_lock_progress_candidate import LockProgress
from services.reassignment_renewal_revalidation_candidate import snapshot,revalidate

def execute_locks(core,roster,history,session_id,acquire,rediscover):
    initial=snapshot(core,roster,history,session_id)
    progress=LockProgress(initial["plan"])
    records={}
    def verify():
        c,r,h=rediscover()
        revalidate(initial,c,r,h,session_id)
    try:
        for resource,identity,qualifier in initial["plan"]:
            key=(resource,identity,qualifier)
            row=progress.acquire(*key,lambda:acquire(*key))
            if type(row) is not dict or not row:
                raise RuntimeError("Missing locked record")
            records[key]=deepcopy(row)
        progress.require_complete()
        verify()
        return dict(snapshot=initial,records=records)
    finally:
        progress.close()
