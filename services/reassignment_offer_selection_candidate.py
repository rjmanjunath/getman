from datetime import datetime, timedelta
from types import MappingProxyType
from copy import deepcopy

class OfferSelectionDenied(ValueError): pass

def require(ok):
    if ok is not True: raise OfferSelectionDenied('Offer selection denied')

def uid(x):
    return type(x) is int and 0 < x < 2**64

def select_offers(decision, candidates, cancelled_driver_ids, now):
    # Internal boundary: decision and complete candidate/history snapshots must
    # originate from trusted transaction-owned verifiers, not client input.
    require(type(decision) in (dict, MappingProxyType))
    require(decision.get('renewal_authorized') is True)
    require(decision.get('operation') == 'GAS_TASK_AUTHORIZE_REASSIGNMENT')
    require(decision.get('task_type') == 'GAS_FILLING')
    task,vendor,target,gen=(decision.get(k) for k in ('task_id','vendor_id','driver_worker_id','next_generation'))
    require(all(uid(x) for x in (task,vendor,target,gen)))
    require(type(now) is datetime and now.tzinfo is None)
    expiry=decision.get('expires_at')
    require(type(expiry) is datetime and expiry.tzinfo is None and expiry>now)
    require(type(cancelled_driver_ids) in (list,tuple))
    require(all(uid(x) for x in cancelled_driver_ids))
    cancelled=set(cancelled_driver_ids)
    require(len(cancelled)==len(cancelled_driver_ids) and target in cancelled)
    require(type(candidates) in (list,tuple))
    seen=set(); users=set(); memberships=set(); rows=[]
    for entry in deepcopy(candidates):
        require(type(entry) is dict and set(entry)=={'worker','account','membership'})
        w,a,m=(entry[k] for k in ('worker','account','membership'))
        require(all(type(x) is dict for x in (w,a,m)))
        wid,user,mid=w.get('id'),w.get('user_id'),m.get('id')
        require(all(uid(x) for x in (wid,user,mid)))
        require(wid not in seen and user not in users and mid not in memberships)
        seen.add(wid); users.add(user); memberships.add(mid)
        require(uid(a.get('id')) and a['id']==user and uid(m.get('worker_id')) and m['worker_id']==wid and uid(m.get('vendor_id')))
        require(w.get('worker_type') in ('DRIVER','TECHNICIAN'))
        require(w.get('approval_status') in ('PENDING','APPROVED','REJECTED','SUSPENDED'))
        require(w.get('availability_status') in ('AVAILABLE','OFFLINE','BUSY'))
        require(a.get('status') in ('PENDING','ACTIVE','SUSPENDED','DISABLED'))
        require(m.get('status') in ('PENDING','ACTIVE','INACTIVE','REMOVED'))
        if m['vendor_id']!=vendor or m['status']!='ACTIVE' or w['worker_type']!='DRIVER' or w['approval_status']!='APPROVED' or a['status']!='ACTIVE' or a.get('roles')!=('DRIVER',) or w['availability_status']=='BUSY' or (wid in cancelled and wid!=target): continue
        rows.append(MappingProxyType(dict(task_id=task,driver_worker_id=wid,recipient_user_id=user,offer_generation=gen,status='PENDING',offered_at=now,expires_at=now+timedelta(minutes=30),offline=w['availability_status']=='OFFLINE')))
    require(target in seen)
    return tuple(sorted(rows,key=lambda x:x['driver_worker_id']))
