#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-notification-lease-policy.Y2jEBvH9"
[[ -d "$SRC" && ! -L "$SRC" && -O "$SRC" && "$(realpath "$SRC")" == "$(realpath "$HOME")/getman-db100-notification-lease-policy.Y2jEBvH9" ]]
OUT=$(mktemp -d "$HOME/getman-db100-notification-lease-adapter.XXXXXXXX")
for f in preparation.py lease_policy.py test_lease_policy.py; do
 [[ -f "$SRC/$f" && ! -L "$SRC/$f" && -O "$SRC/$f" ]]
 cp -- "$SRC/$f" "$OUT/$f"
done
cd "$OUT"
sha256sum -c <<'HASH'
9843d5a97e2273b885b681486d147b2f0b9c506e18ea402c7e5905a15c60697a  preparation.py
6eb041c3ddc675d93abf36c2339a63881bd9cdf5a954b0d0a6b7f49603d80cb0  lease_policy.py
6f843a9d416480991fb31391f5ae32ffd47b450e3e12ab9f3e4c9c963a94cfda  test_lease_policy.py
HASH
cat > lease_adapter.py <<'PY'
"""Offline candidate; dedicated fresh dict-cursor connection, trusted internal caller.
Lease only, never permission to send. Full eligibility must be rechecked at attempt creation.
"""
from datetime import datetime, timedelta
import secrets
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
            t=one('SELECT status,task_type FROM tasks WHERE id=%s FOR UPDATE',(link['task_id'],))
            o=one('SELECT task_id,offer_generation,generation_type,offer_id,recipient_user_id,status,expires_at FROM task_notification_outbox WHERE id=%s FOR UPDATE',(link['outbox_id'],))
            if not t or t['task_type']!='GAS_FILLING' or t['status'] not in ('OFFERED','AWAITING_ASSIGNMENT') or not o or o['task_id']!=link['task_id'] or o['status']!='PENDING': raise LeaseRejected('task/outbox')
            g=one('SELECT status,generation_type FROM task_offer_generations WHERE task_id=%s AND offer_generation=%s FOR UPDATE',(o['task_id'],o['offer_generation']))
            if not g or g['status']!='OPEN' or not g['generation_type'] or g['generation_type']!=o['generation_type']: raise LeaseRejected('generation')
            f=one('SELECT status,expires_at FROM task_offers WHERE id=%s FOR UPDATE',(o['offer_id'],))
            if not f or f['status']!='PENDING': raise LeaseRejected('offer')
            d=one('SELECT id,outbox_id,endpoint_id,recipient_user_id,delivery_status,fencing_version,lease_token,lease_expires_at,expires_at,next_attempt_at,attempt_count,max_attempts FROM notification_deliveries WHERE id=%s FOR UPDATE',(delivery_id,))
            if not d or d['outbox_id']!=link['outbox_id'] or d['recipient_user_id']!=o['recipient_user_id']: raise LeaseRejected('identity')
            e=one('SELECT user_id,endpoint_status,verified_at FROM notification_endpoints WHERE id=%s FOR UPDATE',(d['endpoint_id'],))
            if not e or e['user_id']!=d['recipient_user_id'] or e['endpoint_status']!='ACTIVE' or not e['verified_at']: raise LeaseRejected('endpoint')
            c.execute('SELECT attempt_status,fencing_version FROM notification_delivery_attempts WHERE delivery_id=%s FOR UPDATE',(delivery_id,)); rows=c.fetchall()
            now=one('SELECT UTC_TIMESTAMP(6) AS now')['now']
            if not f['expires_at'] or min(f['expires_at'],o['expires_at'])<=now or e['verified_at']>now: raise LeaseRejected('expired eligibility')
            epoch=datetime(1970,1,1)
            def us(x): return None if x is None else (x-epoch)//timedelta(microseconds=1)
            expiry=min(d['expires_at'],f['expires_at'],o['expires_at'])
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
PY
python3 -I -B -c 'import ast,pathlib; ast.parse(pathlib.Path("lease_adapter.py").read_text()); print("Adapter syntax PASS")'
python3 -I -B -c 'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("test_lease_policy.py",run_name="__main__")' 2>&1 | tee regression.log
sha256sum preparation.py lease_policy.py test_lease_policy.py lease_adapter.py regression.log > SHA256SUMS
sha256sum -c SHA256SUMS
echo "Candidate: $OUT"
echo 'Adapter integration: PENDING; database connections NONE; SQL executed NONE; production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE'
