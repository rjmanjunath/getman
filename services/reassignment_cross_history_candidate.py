"""Offline renewal cross-history; trusted locked records required."""
from copy import deepcopy
from types import MappingProxyType
from services.reassignment_cancellation_generation_candidate import evaluate_history
from services.task_offer_evidence_candidate import verify_offer
from services.task_cancellation_evidence_candidate import verify_cancellations
from services.task_reassignment_evidence_v3_candidate import verify_reassignment
from services.task_claim_evidence_v4_candidate import verify_assignment_offer_history, verify_authorization_generation_history
from services.task_historical_authority_candidate import verify_historical_authority

class RenewalCrossHistoryDenied(ValueError):
    pass

def require(ok):
    if ok is not True:
        raise RenewalCrossHistoryDenied('Invalid renewal cross-history')

def evaluate_cross_history(payload, vendor_id, task_status, records, now):
    keys={'assignments','cancellations','events','workers','generations'}
    require(type(records) is dict and set(records)==keys|{'offers','authorizations','authority_records'})
    r=deepcopy(records)
    for rows in r.values():
        require(type(rows) in (list,tuple))
    h=evaluate_history(payload,vendor_id,task_status,{k:r[k] for k in keys},now)
    task=h['task_id']; driver=h['driver_worker_id']; current=h['current_generation']
    a,c,g,o,gr=(r[k] for k in ('assignments','cancellations','generations','offers','authorizations'))
    require(bool(o))
    # The offer verifier validates all rows even when no claim is requested.
    verify_offer(task,driver,o[0]['id'],current,task_status,False,g,o,now)
    require(verify_assignment_offer_history(task,a,g,o,now) is True)
    require(verify_authorization_generation_history(task,vendor_id,g,gr,a,o,now) is True)
    gm={row['offer_generation']:row for row in g}
    grants={row['offer_generation']:row for row in gr}
    require(set(grants)==set(gm)-{0})
    require(len(r['authority_records'])==len(gr))
    def history(t,v,cc,aa,clock):
        require(t==task and v==vendor_id and cc==c and aa==a and clock==now)
        return verify_cancellations(t,v,driver,cc,aa,r['events'],r['workers'],clock)['history_verified'] is True
    def authority(gid,actor,role,v,at):
        matches=[row for row in gr if row['id']==gid]
        require(len(matches)==1)
        row=matches[0]
        require((actor,role,v,at)==(row['authorized_by_user_id'],row['authorized_by_role'],row['vendor_id'],row['authorized_at']))
        return verify_historical_authority(row,r['authority_records'],now) is True
    verify_reassignment(task,vendor_id,driver,current,g,c,gr,a,history,authority,now)
    for row in c:
        assignment=next(x for x in a if x['id']==row['assignment_id'])
        accepted=[x for x in o if x['status']=='ACCEPTED' and x['driver_worker_id']==row['driver_worker_id'] and x['accepted_at']==assignment['assigned_at']]
        require(len(accepted)==1)
        n=accepted[0]['offer_generation']
        for k,gen in gm.items():
            if k<=n:
                require(gen['status']=='CLOSED' and gen['closed_at']<=row['cancelled_at'])
            else:
                require(gen['created_at']>=row['cancelled_at'])
    for n,grant in grants.items():
        gen=gm[n]; status=grant['status']
        accepted=[x for x in o if x['offer_generation']==n and x['status']=='ACCEPTED']
        if gen['status']=='CLOSED':
            require(status!='ACTIVE' and grant['closed_at']<=gen['closed_at'])
        elif status not in ('ACTIVE','EXPIRED'):
            require(False)
        if accepted:
            offer=accepted[0]; at=offer['accepted_at']
            prior=[x for x in c if x['driver_worker_id']==offer['driver_worker_id'] and x['cancelled_at']<=gen['created_at']]
            if prior:
                require(status=='CONSUMED' and grant['driver_worker_id']==offer['driver_worker_id'] and at<grant['expires_at'])
            elif status=='SUPERSEDED':
                require(grant['closed_at']==at and at<grant['expires_at'])
            elif status=='EXPIRED':
                require(grant['expires_at']<=grant['closed_at']<=at)
            else:
                require(False)
    result=dict(h)
    result['offer_grant_cross_history_verified']=True
    return MappingProxyType(result)
