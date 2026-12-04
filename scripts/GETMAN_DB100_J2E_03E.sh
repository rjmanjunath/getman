#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-notification-lease-adapter.9s4082Lc"
[[ -d "$SRC" && ! -L "$SRC" && -O "$SRC" && "$(realpath "$SRC")" == "$(realpath "$HOME")/getman-db100-notification-lease-adapter.9s4082Lc" ]]
OUT=$(mktemp -d "$HOME/getman-db100-notification-lease-v2.XXXXXXXX")
for f in preparation.py lease_policy.py lease_adapter.py; do
 [[ -f "$SRC/$f" && ! -L "$SRC/$f" && -O "$SRC/$f" ]]
 cp -- "$SRC/$f" "$OUT/$f"
done
cd "$OUT"
sha256sum -c <<'HASH'
9843d5a97e2273b885b681486d147b2f0b9c506e18ea402c7e5905a15c60697a  preparation.py
6eb041c3ddc675d93abf36c2339a63881bd9cdf5a954b0d0a6b7f49603d80cb0  lease_policy.py
389badfd1be9179a4591ca092c5271e02af0ca067ca9829b8d9585707cdeca50  lease_adapter.py
HASH
cat > lease_adapter_v2.py <<'CANDIDATE_PY'
"""Offline candidate; dedicated fresh dict-cursor connection, trusted internal caller.
Lease only, never permission to send. Preparation checks repeated under locks; role and historical evidence hardening pending.
"""
from datetime import datetime, timedelta
import secrets
from preparation import require
from lease_policy import Delivery, Attempt, acquire_lease, LeaseRejected
class OutcomeUnknown(Exception): pass

def acquire(factory, delivery_id, seconds=60):
    if type(delivery_id) is not int or not 0<delivery_id<2**64 or type(seconds) is not int or not 1<=seconds<=120:
        raise LeaseRejected('invalid input')
    db=factory(); committing=False
    try:
        with db.cursor() as c:
            def one(sql,args=()):
                c.execute(sql,args); return c.fetchone()
            c.execute('SET TRANSACTION ISOLATION LEVEL READ COMMITTED'); db.begin()
            link=one('SELECT o.task_id,d.outbox_id FROM notification_deliveries d JOIN task_notification_outbox o ON o.id=d.outbox_id WHERE d.id=%s',(delivery_id,))
            if not link: raise LeaseRejected('missing delivery')
            task=link['task_id']; outbox=link['outbox_id']
            initial=one('SELECT endpoint_id FROM notification_deliveries WHERE id=%s',(delivery_id,))
            if not initial: raise LeaseRejected('missing delivery')
            endpoint=initial['endpoint_id']
            t=one('SELECT id,vendor_id,task_type,status FROM tasks WHERE id=%s FOR UPDATE',(task,))
            require(t and t['task_type']=='GAS_FILLING' and t['status'] in ('OFFERED','AWAITING_ASSIGNMENT'),'task')
            o=one('SELECT * FROM task_notification_outbox WHERE id=%s AND task_id=%s FOR UPDATE',(outbox,task))
            require(o and o['status']=='PENDING','outbox')
            g=one('SELECT * FROM task_offer_generations WHERE task_id=%s AND offer_generation=%s FOR UPDATE',(task,o['offer_generation']))
            require(g and g['status']=='OPEN' and g['generation_type'] in ('INITIAL','CONTINUATION','REASSIGNMENT') and g['generation_type']==o['generation_type'] and o['event_type']=='DRIVER_'+g['generation_type']+'_OFFER','generation')
            f=one('SELECT * FROM task_offers WHERE id=%s FOR UPDATE',(o['offer_id'],))
            w=one('SELECT * FROM workers WHERE id=%s FOR UPDATE',(o['driver_worker_id'],))
            require(w and w['worker_type']=='DRIVER' and w['approval_status']=='APPROVED' and w['availability_status'] in ('AVAILABLE','OFFLINE') and w['user_id']==o['recipient_user_id'],'worker')
            require(f and f['task_id']==task and f['driver_worker_id']==w['id'] and f['offer_generation']==o['offer_generation'] and f['status']=='PENDING','offer')
            u=one('SELECT status FROM users WHERE id=%s FOR UPDATE',(w['user_id'],))
            v=one('SELECT status FROM vendors WHERE id=%s FOR UPDATE',(t['vendor_id'],))
            m=one('SELECT id FROM vendor_workers WHERE active_worker_id=%s AND vendor_id=%s AND ended_at IS NULL FOR UPDATE',(w['id'],t['vendor_id']))
            require(u and u['status']=='ACTIVE' and v and v['status']=='APPROVED' and m,'membership')
            require(not one('SELECT id FROM task_assignments WHERE active_task_id=%s FOR UPDATE',(task,)),'assigned task')
            require(not one('SELECT id FROM task_assignments WHERE active_worker_id=%s FOR UPDATE',(w['id'],)),'busy worker')
            e=one('SELECT id,user_id,endpoint_status,verified_at FROM notification_endpoints WHERE id=%s FOR UPDATE',(endpoint,))
            require(e and e['user_id']==w['user_id'] and e['endpoint_status']=='ACTIVE' and e['verified_at'],'endpoint')
            cancel=one('SELECT id FROM task_driver_cancellations WHERE task_id=%s AND driver_worker_id=%s ORDER BY cancelled_at DESC,id DESC LIMIT 1 FOR UPDATE',(task,w['id']))
            grant=None
            if cancel or g['generation_type']=='REASSIGNMENT':
                grant=one('SELECT * FROM task_reassignment_authorizations WHERE task_id=%s AND offer_generation=%s FOR UPDATE',(task,o['offer_generation']))
                require(grant and grant['vendor_id']==t['vendor_id'],'grant')
                ev=one('SELECT * FROM task_reassignment_authority_evidence WHERE authorization_id=%s FOR UPDATE',(grant['id'],))
                require(ev,'authority evidence')
                for k in ('task_id','vendor_id','driver_worker_id','cancellation_id','offer_generation','request_id','request_fingerprint','reason','authorized_at','expires_at'):
                    require(ev[k]==grant[k],'authority mismatch')
                require(ev['actor_user_id']==grant['authorized_by_user_id'] and ev['actor_role']==grant['authorized_by_role'] and ev['operation']=='GAS_TASK_AUTHORIZE_REASSIGNMENT' and ev['authorization_revision']>0,'authority identity')
                for k in ('account_active','session_valid','revision_current','role_verified','winning_vendor_verified','resource_verified'):
                    require(ev[k+'_at_authorization']==1,'authority flags')
                require(ev['actor_role']=='ADMIN' or (ev['actor_role']=='VENDOR' and ev['winning_vendor_owned_at_authorization']==1),'authority role')
            if g['generation_type']=='CONTINUATION':
                s=one('SELECT session_status FROM gas_filling_sessions WHERE id=%s AND task_id=%s FOR UPDATE',(g['preceding_session_id'],task))
                require(s and s['session_status']=='PROOF_SUBMITTED','continuation')
            now=one('SELECT UTC_TIMESTAMP(6) AS now',())['now']
            require(o['created_at']<=now<o['expires_at'] and f['offered_at']<=now and f['expires_at'] and now<f['expires_at'] and e['verified_at']<=now,'expiry')
            if cancel:
                require(grant and grant['driver_worker_id']==w['id'] and grant['cancellation_id']==cancel['id'] and grant['status']=='ACTIVE' and grant['authorized_at']<=now<grant['expires_at'],'personal grant')
            elif grant:
                require(grant['status'] in ('ACTIVE','EXPIRED'),'generation grant status')
            expiry=min(o['expires_at'],f['expires_at'],grant['expires_at'] if cancel else o['expires_at'])
            eligibility_expiry=expiry
            d=one('SELECT id,outbox_id,endpoint_id,recipient_user_id,delivery_status,fencing_version,lease_token,lease_expires_at,expires_at,next_attempt_at,attempt_count,max_attempts FROM notification_deliveries WHERE id=%s FOR UPDATE',(delivery_id,))
            require(d and d['outbox_id']==outbox and d['endpoint_id']==endpoint and d['recipient_user_id']==w['user_id'],'delivery identity')
            c.execute('SELECT attempt_status,fencing_version FROM notification_delivery_attempts WHERE delivery_id=%s FOR UPDATE',(delivery_id,)); rows=c.fetchall()
            now=one('SELECT UTC_TIMESTAMP(6) AS now')['now']
            if not f['expires_at'] or min(f['expires_at'],o['expires_at'])<=now or e['verified_at']>now: raise LeaseRejected('expired eligibility')
            epoch=datetime(1970,1,1)
            def us(x): return None if x is None else (x-epoch)//timedelta(microseconds=1)
            expiry=min(d['expires_at'],eligibility_expiry)
            model=Delivery(delivery_id,d['delivery_status'],d['fencing_version'],us(d['lease_expires_at']),us(expiry),us(d['next_attempt_at']),d['attempt_count'],d['max_attempts'],d['lease_token'])
            token=secrets.token_bytes(32)
            grant=acquire_lease(model,[Attempt(r['attempt_status'],r['fencing_version']) for r in rows],now=us(now),lease_seconds=seconds*1000000,token=token)
            until=epoch+timedelta(microseconds=grant.delivery.lease_expires_at)
            c.execute("UPDATE notification_deliveries SET delivery_status='PROCESSING', fencing_version=fencing_version+1, lease_token=%s, lease_expires_at=%s,next_attempt_at=NULL WHERE id=%s AND fencing_version=%s AND delivery_status=%s AND UTC_TIMESTAMP(6)<%s",(token,until,delivery_id,d['fencing_version'],d['delivery_status'],until))
            if c.rowcount!=1: raise LeaseRejected('lease update rejected')
        committing=True; db.commit(); return (delivery_id,token,grant.fencing_version,until)
    except BaseException as exc:
        if committing: raise OutcomeUnknown('commit uncertain; do not dispatch') from exc
        try: db.rollback()
        except BaseException as err: raise OutcomeUnknown('rollback uncertain') from err
        raise
    finally:
        try: db.close()
        except Exception: pass
CANDIDATE_PY
python3 -I -B -c 'import ast,pathlib; ast.parse(pathlib.Path("lease_adapter_v2.py").read_text()); print("V2 syntax PASS")'
sha256sum preparation.py lease_policy.py lease_adapter.py lease_adapter_v2.py > SHA256SUMS
sha256sum -c SHA256SUMS
echo "Candidate: $OUT"
echo 'Behavioral tests PENDING; database connections NONE; SQL executed NONE; provider calls NONE; production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE'
