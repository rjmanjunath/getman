from hashlib import sha256
from json import dumps
from types import MappingProxyType
from services.reassignment_request_candidate import validate_request

class RenewalReplayDenied(ValueError): pass

def require(ok):
    if ok is not True: raise RenewalReplayDenied('Renewal replay denied')

def uid(v):
    return type(v) is int and 0 < v < 2**64

def fingerprint(actor_user_id,payload):
    require(uid(actor_user_id))
    r=validate_request(payload)
    values=['GETMAN:GAS_TASK_AUTHORIZE_REASSIGNMENT:V1',actor_user_id,r['task_id'],r['driver_worker_id'],r['expected_generation'],r['request_id'],r['reason'],r['expires_at'].isoformat(timespec='seconds')+'Z']
    return sha256(dumps(values,ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()

def resolve_replay(actor_user_id,payload,rows,authority_verified):
    require(authority_verified is True)
    f=fingerprint(actor_user_id,payload)
    r=validate_request(payload)
    require(type(rows) in (list,tuple) and len(rows)<=1)
    if not rows:
        return MappingProxyType(dict(decision='NEW',fingerprint=f,authorization_id=None,offer_generation=None))
    g=rows[0]
    require(type(g) is dict)
    require(uid(g.get('id')) and uid(g.get('authorized_by_user_id')) and g['authorized_by_user_id']==actor_user_id)
    require(g.get('authorized_by_role') in ('ADMIN','VENDOR'))
    require(g.get('request_id')==r['request_id'] and g.get('request_fingerprint')==f)
    for k in ('task_id','driver_worker_id'):
        require(uid(g.get(k)) and g[k]==r[k])
    require(uid(g.get('offer_generation')) and g['offer_generation']==r['expected_generation']+1)
    require(g.get('reason')==r['reason'] and g.get('expires_at')==r['expires_at'])
    require(g.get('status') in ('ACTIVE','CONSUMED','REVOKED','SUPERSEDED','EXPIRED'))
    return MappingProxyType(dict(decision='REPLAY',fingerprint=f,authorization_id=g['id'],offer_generation=g['offer_generation']))
