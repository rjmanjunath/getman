from copy import deepcopy
from types import MappingProxyType
from services.reassignment_identity_resource_candidate import compose_identity_resource
from services.reassignment_cross_history_candidate import evaluate_cross_history
from services.reassignment_operational_policy_candidate import evaluate_policy
class RenewalCompositionDenied(ValueError): pass
def require(ok):
    if ok is not True: raise RenewalCompositionDenied('Renewal composition denied')
def authorize_renewal(payload, identity_records, history_records, now):
    require(type(identity_records) is dict and type(history_records) is dict)
    i,h=deepcopy(identity_records),deepcopy(history_records)
    require('assignments' in i and 'assignments' in h)
    require(type(i['assignments']) in (list,tuple))
    require(type(h['assignments']) in (list,tuple))
    require(tuple(i['assignments'])==tuple(h['assignments']))
    a=compose_identity_resource(payload,i,now)
    b=evaluate_cross_history(payload,a['vendor_id'],a['task_status'],h,now)
    for key in ('task_id','vendor_id','driver_worker_id'): require(a[key]==b[key])
    require(b['current_generation']==a['expected_generation'] and b['next_generation']==b['current_generation']+1)
    require(b['offer_grant_cross_history_verified'] is True)
    workers=[w for w in h['workers'] if w['id']==a['driver_worker_id']]
    require(len(workers)==1 and workers[0]['user_id']==a['driver_user_id'])
    evidence=dict(a['evidence'])
    for key in ('history_verified','cancellation_verified','generation_current'):
        require(b[key] is True and key not in evidence); evidence[key]=b[key]
    policy=evaluate_policy(a['operation'],a['actor_role'],a['task_type'],evidence)
    require(policy['policy_matched'] is True and policy['automatic_assignment_allowed'] is False)
    result=dict(a)
    result.update(evidence=MappingProxyType(evidence),policy=policy,cancellation_id=b['cancellation_id'],latest_task_cancellation_id=b['latest_task_cancellation_id'],current_generation=b['current_generation'],next_generation=b['next_generation'],offer_grant_cross_history_verified=True,renewal_authorized=True)
    return MappingProxyType(result)
