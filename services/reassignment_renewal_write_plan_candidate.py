from datetime import datetime
from types import MappingProxyType
class RenewalPlanDenied(ValueError): pass
def require(ok):
    if ok is not True: raise RenewalPlanDenied('Invalid renewal plan')
def uint(x,zero=False):
    return type(x) is int and (0 if zero else 1)<=x<2**64
def build_write_plan(decision, generation, grants, offers, now):
    require(type(decision) is MappingProxyType and type(now) is datetime and now.tzinfo is None)
    d=decision
    require(d['renewal_authorized'] is True and d['offer_grant_cross_history_verified'] is True)
    require(d['operation']=='GAS_TASK_AUTHORIZE_REASSIGNMENT' and d['actor_role'] in ('ADMIN','VENDOR'))
    require(d['policy']['policy_matched'] is True and d['policy']['automatic_assignment_allowed'] is False)
    for k in ('task_id','vendor_id','driver_worker_id','actor_user_id','cancellation_id'): require(uint(d[k]))
    g=d['current_generation']; require(uint(g,True) and uint(d['next_generation']) and d['next_generation']==g+1 and d['expected_generation']==g)
    require(type(d['expires_at']) is datetime and d['expires_at'].tzinfo is None and now<d['expires_at'])
    require(type(generation) is dict and generation['task_id']==d['task_id'] and generation['offer_generation']==g)
    opened=generation['status']=='OPEN'
    require((opened and d['task_status']=='OFFERED' and generation['closed_at'] is None) or (generation['status']=='CLOSED' and d['task_status']=='AWAITING_ASSIGNMENT' and type(generation['closed_at']) is datetime and generation['closed_at']<=now))
    require(type(grants) in (list,tuple) and type(offers) in (list,tuple))
    active=[]; pending=[]; seen=set()
    for row in grants:
        require(type(row) is dict and row['task_id']==d['task_id'] and row['vendor_id']==d['vendor_id'] and uint(row['id']) and row['id'] not in seen)
        seen.add(row['id']); require(uint(row['offer_generation']) and row['offer_generation']<=g)
        require(row['status'] in ('ACTIVE','CONSUMED','REVOKED','SUPERSEDED','EXPIRED'))
        if row['status']=='ACTIVE':
            require(opened and row['offer_generation']==g and row['closed_at'] is None and type(row['expires_at']) is datetime)
            active.append((row['id'],'EXPIRED' if now>=row['expires_at'] else 'SUPERSEDED'))
    require(len(active)<=1)
    seen=set()
    for row in offers:
        require(type(row) is dict and row['task_id']==d['task_id'] and uint(row['id']) and row['id'] not in seen)
        seen.add(row['id']); require(uint(row['offer_generation'],True) and row['offer_generation']<=g)
        require(row['status'] in ('PENDING','ACCEPTED','EXPIRED','REVOKED'))
        if row['status']=='PENDING':
            require(opened and row['offer_generation']==g); pending.append(row['id'])
    steps=[]
    if pending: steps.append('REVOKE_STALE_OFFERS')
    if opened: steps.append('CLOSE_GENERATION')
    if active: steps.append('CLOSE_AUTHORIZATION')
    steps.extend(('INSERT_GENERATION','INSERT_AUTHORIZATION','INSERT_AUTHORITY_RECEIPT','INSERT_ELIGIBLE_OFFERS','MARK_TASK_OFFERED','INSERT_AUDIT','INSERT_NOTIFICATION_OUTBOX'))
    return MappingProxyType(dict(task_id=d['task_id'],vendor_id=d['vendor_id'],driver_worker_id=d['driver_worker_id'],actor_user_id=d['actor_user_id'],cancellation_id=d['cancellation_id'],current_generation=g,next_generation=g+1,stale_offer_ids=tuple(sorted(pending)),close_generation=opened,previous_authorization=active[0] if active else None,steps=tuple(steps),automatic_assignment=False))
