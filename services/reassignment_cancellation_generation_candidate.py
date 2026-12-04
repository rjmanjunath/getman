"""Offline cancellation and generation boundary; not complete renewal authority.
Requires complete trusted records under transaction locks. Offer and grant
cross-history verification is a separate mandatory gate before any write.
"""
from datetime import datetime
from copy import deepcopy
from types import MappingProxyType
from services.reassignment_request_candidate import validate_request, validate_renewal_time
from services.task_assignment_evidence_candidate import verify_assignments
from services.task_cancellation_evidence_candidate import verify_cancellations

class RenewalHistoryDenied(ValueError):
    pass

def require(value):
    if value is not True:
        raise RenewalHistoryDenied('Invalid renewal history')

def evaluate_history(payload, vendor_id, task_status, records, now):
    request=validate_request(payload)
    require(validate_renewal_time(request,now) is True)
    require(type(vendor_id) is int and 0<vendor_id<2**64)
    require(task_status in ('AWAITING_ASSIGNMENT','OFFERED'))
    require(type(records) is dict and set(records)=={'assignments','cancellations','events','workers','generations'})
    r=deepcopy(records)
    task=request['task_id']; driver=request['driver_worker_id']
    a=verify_assignments(task,driver,'GAS_FILLING',r['assignments'])
    require(a['unassigned_task'] is True)
    require(all(row['status']=='REVOKED' for row in r['assignments']))
    h=verify_cancellations(task,vendor_id,driver,r['cancellations'],r['assignments'],r['events'],r['workers'],now)
    require(h['history_verified'] is True and h['cancellation_verified'] is True)
    require(h['latest_driver_cancellation_id'] is not None)
    rows=r['generations']
    require(type(rows) in (list,tuple) and len(rows)>0)
    seen={}
    for row in rows:
        require(type(row) is dict)
        require(type(row.get('task_id')) is int and row['task_id']==task)
        g=row.get('offer_generation')
        require(type(g) is int and 0<=g<2**64 and g not in seen)
        created=row.get('created_at'); closed=row.get('closed_at')
        require(type(created) is datetime and created.tzinfo is None and created<=now)
        require('closed_at' in row)
        if row.get('status')=='OPEN':
            require(closed is None)
        else:
            require(row.get('status')=='CLOSED')
            require(type(closed) is datetime and closed.tzinfo is None and created<=closed<=now)
        seen[g]=row
    ordered=sorted(seen)
    require(all(g==i for i,g in enumerate(ordered)))
    for g in ordered[:-1]:
        require(seen[g]['status']=='CLOSED')
        require(seen[g]['closed_at']<=seen[g+1]['created_at'])
    current=ordered[-1]; last=seen[current]
    require(current==request['expected_generation'])
    cancelled=h['latest_task_cancelled_at']
    require(type(cancelled) is datetime)
    if task_status=='AWAITING_ASSIGNMENT':
        require(last['status']=='CLOSED' and last['created_at']<=cancelled and last['closed_at']<=cancelled)
    else:
        require(last['status']=='OPEN' and current>0 and last['created_at']>=cancelled)
    return MappingProxyType(dict(task_id=task,vendor_id=vendor_id,driver_worker_id=driver,
        cancellation_id=h['latest_driver_cancellation_id'],latest_task_cancellation_id=h['latest_task_cancellation_id'],
        history_verified=True,cancellation_verified=True,generation_current=True,
        current_generation=current,next_generation=current+1,
        offer_grant_cross_history_verified=False))
