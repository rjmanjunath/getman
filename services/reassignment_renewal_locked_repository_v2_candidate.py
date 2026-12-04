"""Renewal repository with roster concurrency protection."""
from services.reassignment_renewal_locked_repository_candidate import acquire_records
from services.reassignment_roster_concurrency_candidate import verify_roster_concurrency

def acquire_verified_records(context,principal,core,roster,history,rediscover,clock):
    context.require_active()
    result=acquire_records(context,principal,core,roster,history,rediscover,clock)
    context.require_active()
    if verify_roster_concurrency(context.cursor,result["roster"]) is not True:
        raise RuntimeError("Roster concurrency verification failed")
    context.require_active()
    return result
