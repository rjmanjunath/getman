from copy import deepcopy
from types import MappingProxyType
from services.reassignment_authorization_composition_candidate import authorize_renewal
from services.reassignment_renewal_write_plan_candidate import build_write_plan

def prepare_renewal(payload, identity_records, history_records, now):
    if any(type(x) is not dict for x in (payload,identity_records,history_records)):
        raise ValueError('Invalid renewal inputs')
    p,i,h=deepcopy((payload,identity_records,history_records))
    d=authorize_renewal(p,i,h,now)
    current=[g for g in h['generations'] if g['offer_generation']==d['current_generation']]
    if len(current)!=1: raise ValueError('Ambiguous current generation')
    plan=build_write_plan(d,current[0],h['authorizations'],h['offers'],now)
    return MappingProxyType(dict(decision=d,plan=plan))
