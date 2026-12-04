from copy import deepcopy
from types import MappingProxyType
from services.reassignment_renewal_integration_candidate import prepare_renewal
from services.reassignment_offer_selection_candidate import select_offers

def prepare_with_offers(payload, identity_records, history_records, roster, now):
    if type(roster) not in (list, tuple):
        raise ValueError('Invalid roster')
    p,i,h,rows=deepcopy((payload,identity_records,history_records,roster))
    result=prepare_renewal(p,i,h,now)
    d=result['decision']
    expected={k:i['target_'+k] for k in ('worker','account','membership')}
    matches=[x for x in rows if type(x) is dict and type(x.get('worker')) is dict and x['worker'].get('id')==d['driver_worker_id']]
    if len(matches)!=1 or matches[0]!=expected:
        raise ValueError('Target roster snapshot mismatch')
    cancelled=tuple(sorted({c['driver_worker_id'] for c in h['cancellations']}))
    offers=select_offers(d,rows,cancelled,now)
    return MappingProxyType(dict(decision=d,plan=result['plan'],offers=offers))
