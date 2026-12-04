from types import MappingProxyType
from services.reassignment_renewal_offer_integration_candidate import prepare_with_offers
from services.reassignment_renewal_replay_candidate import resolve_replay

class RenewalWriteDenied(ValueError): pass

def execute_new(repo, payload, identity, history, roster, now, replay_rows):
    # Caller owns transaction, locks, complete snapshots and rollback.
    result=prepare_with_offers(payload,identity,history,roster,now)
    d,p,offers=result['decision'],result['plan'],result['offers']
    replay=resolve_replay(d['actor_user_id'],payload,replay_rows,True)
    if replay['decision']!='NEW' or not offers:
        raise RenewalWriteDenied('NEW with nonempty recipients required')
    def one(method,*args):
        n=getattr(repo,method)(*args)
        if type(n) is not int or n!=1: raise RenewalWriteDenied(method)
    def insert(method,*args):
        n=getattr(repo,method)(*args)
        if type(n) is not int or not 0<n<2**64: raise RenewalWriteDenied(method)
        return n
    for oid in p['stale_offer_ids']: one('revoke_offer',d,oid,now)
    if p['close_generation']: one('close_generation',d,now)
    if p['previous_authorization'] is not None: one('close_authorization',d,p['previous_authorization'],now)
    one('insert_generation',d,now)
    aid=insert('insert_authorization',d,replay['fingerprint'],now)
    insert('insert_authority_receipt',d,aid,replay['fingerprint'],now)
    ids=[]
    for offer in offers: ids.append(insert('insert_offer',offer))
    if len(set(ids))!=len(ids): raise RenewalWriteDenied('Duplicate inserted offer ID')
    one('mark_task_offered',d,now)
    insert('insert_audit',d,aid,now)
    for offer,oid in zip(offers,ids): insert('insert_notification',d,offer,oid,now)
    return MappingProxyType(dict(authorization_id=aid,offer_generation=d['next_generation'],offer_ids=tuple(ids)))
