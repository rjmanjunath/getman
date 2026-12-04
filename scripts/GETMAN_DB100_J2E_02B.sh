#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
OUT=$(mktemp -d "$HOME/getman-db100-notification-preparation.XXXXXXXX")
cat > "$OUT/preparation.py" <<'PY'
"""Offline candidate. Trusted internal caller and dedicated dict-cursor connection only."""
import hashlib
class Rejected(Exception): pass
class OutcomeUnknown(Exception): pass

def require(ok, reason):
    if not ok: raise Rejected(reason)

def prepare(factory, task, outbox, endpoint):
    require(all(type(x) is int and 0<x<2**64 for x in (task,outbox,endpoint)), 'identity')
    db=factory()
    committing=False
    try:
        with db.cursor() as c:
            def one(sql,args):
                c.execute(sql,args); return c.fetchone()
            c.execute('SET TRANSACTION ISOLATION LEVEL READ COMMITTED')
            db.begin()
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
            old=one('SELECT id FROM notification_deliveries WHERE outbox_id=%s AND endpoint_id=%s FOR UPDATE',(outbox,endpoint))
            if old:
                db.rollback(); return old['id']
            key=hashlib.sha256(f'getman-notification-v1:{outbox}:{endpoint}'.encode()).hexdigest()
            c.execute('INSERT INTO notification_deliveries (outbox_id,endpoint_id,recipient_user_id,idempotency_key,max_attempts,created_at,next_attempt_at,expires_at) VALUES (%s,%s,%s,%s,3,%s,%s,%s)',(outbox,endpoint,w['user_id'],key,now,now,expiry))
            result=c.lastrowid
        committing=True
        db.commit()
        return result
    except Exception as exc:
        if committing: raise OutcomeUnknown('commit acknowledgement uncertain') from exc
        try: db.rollback()
        except Exception as rollback: raise OutcomeUnknown('rollback uncertain') from rollback
        raise
    finally:
        try: db.close()
        except Exception: pass
PY
python3 - "$OUT/preparation.py" <<'PY'
import ast,sys,pathlib
ast.parse(pathlib.Path(sys.argv[1]).read_text())
print('Candidate Python syntax: PASS')
PY
(cd "$OUT"; sha256sum preparation.py > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Candidate: $OUT"
echo 'Database connections NONE; SQL executed NONE; production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE'
