#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-notification-lease-v2.QnYRCO70"
[[ -d "$SRC" && ! -L "$SRC" && -O "$SRC" && "$(realpath "$SRC")" == "$(realpath "$HOME")/getman-db100-notification-lease-v2.QnYRCO70" ]]
OUT=$(mktemp -d "$HOME/getman-db100-notification-v2-regression.XXXXXXXX")
for f in preparation.py lease_policy.py lease_adapter.py lease_adapter_v2.py; do
 [[ -f "$SRC/$f" && ! -L "$SRC/$f" && -O "$SRC/$f" ]]
 cp -- "$SRC/$f" "$OUT/$f"
done
cd "$OUT"
sha256sum -c <<'HASH'
9843d5a97e2273b885b681486d147b2f0b9c506e18ea402c7e5905a15c60697a  preparation.py
6eb041c3ddc675d93abf36c2339a63881bd9cdf5a954b0d0a6b7f49603d80cb0  lease_policy.py
389badfd1be9179a4591ca092c5271e02af0ca067ca9829b8d9585707cdeca50  lease_adapter.py
ff9eca9a2537154b24a74f2611beefeda16a6aa183393d9775f5dc90b42abcd2  lease_adapter_v2.py
HASH
cat > test_v2.py <<'TESTPY'
import unittest
from datetime import datetime,timedelta
from lease_adapter_v2 import acquire,OutcomeUnknown,LeaseRejected
from preparation import Rejected
NOW=datetime(2026,1,1); END=NOW+timedelta(seconds=90)
class DB:
 def __init__(self,changes=None,update=1,fail=False):
  self.changes=changes or {}; self.update=update; self.fail=fail; self.commits=0; self.rollbacks=0; self.closed=False; self.writes=[]
 def cursor(self): return self
 def __enter__(self): return self
 def __exit__(self,*a): pass
 def begin(self): pass
 def commit(self):
  self.commits+=1
  if self.fail: raise OSError('lost ack')
 def rollback(self): self.rollbacks+=1
 def close(self): self.closed=True
 def execute(self,sql,args=()):
  self.row=None; self.rows=[]
  if sql.startswith('SET '): return
  if sql.startswith('UPDATE '): self.writes.append(args); self.rowcount=self.update; return
  if 'FROM notification_delivery_attempts ' in sql: self.rows=self.changes.get('attempts',[]); return
  grant=dict(id=9,task_id=1,vendor_id=7,driver_worker_id=8,cancellation_id=10,offer_generation=1,request_id='r',request_fingerprint='a'*64,reason='renew',authorized_at=NOW,expires_at=END,status='ACTIVE',authorized_by_user_id=11,authorized_by_role='ADMIN')
  ev={**grant,'actor_user_id':11,'actor_role':'ADMIN','operation':'GAS_TASK_AUTHORIZE_REASSIGNMENT','authorization_revision':1}
  ev.update({k+'_at_authorization':1 for k in ('account_active','session_valid','revision_current','role_verified','winning_vendor_verified','resource_verified')})
  cases=[('JOIN task_notification_outbox',dict(task_id=1,outbox_id=2)),('FROM tasks ',dict(id=1,vendor_id=7,status='OFFERED',task_type='GAS_FILLING')),('FROM task_notification_outbox ',dict(task_id=1,offer_generation=0,generation_type='INITIAL',event_type='DRIVER_INITIAL_OFFER',offer_id=3,driver_worker_id=8,recipient_user_id=4,status='PENDING',created_at=NOW,expires_at=END)),('FROM task_offer_generations ',dict(status='OPEN',generation_type='INITIAL',preceding_session_id=12)),('FROM task_offers ',dict(task_id=1,driver_worker_id=8,offer_generation=0,status='PENDING',offered_at=NOW,expires_at=END)),('FROM workers ',dict(id=8,user_id=4,worker_type='DRIVER',approval_status='APPROVED',availability_status='AVAILABLE')),('FROM users ',dict(status='ACTIVE')),('FROM vendors ',dict(status='APPROVED')),('FROM vendor_workers ',dict(id=1)),('active_task_id=',None),('active_worker_id=',None),('FROM notification_endpoints ',dict(id=6,user_id=4,endpoint_status='ACTIVE',verified_at=NOW)),('FROM task_driver_cancellations ',None),('FROM task_reassignment_authorizations ',grant),('FROM task_reassignment_authority_evidence ',ev),('FROM gas_filling_sessions ',dict(session_status='PROOF_SUBMITTED')),('FROM notification_deliveries ',dict(id=5,outbox_id=2,endpoint_id=6,recipient_user_id=4,delivery_status='PENDING',fencing_version=0,lease_token=None,lease_expires_at=None,expires_at=END,next_attempt_at=NOW,attempt_count=0,max_attempts=3)),('UTC_TIMESTAMP(6) AS now',dict(now=NOW))]
  for key,row in cases:
   if key in sql:
    change=self.changes.get(key,{})
    self.row=None if change is None else ({**(row or {}),**change} if row is not None or change else None); return
  raise AssertionError(sql)
 def fetchone(self): return self.row
 def fetchall(self): return self.rows
class Tests(unittest.TestCase):
 def reject(self,changes=None,update=1):
  d=DB(changes,update)
  with self.assertRaises((Rejected,LeaseRejected)): acquire(lambda:d,5)
  self.assertEqual((d.commits,d.rollbacks,d.closed),(0,1,True))
  if update: self.assertEqual(d.writes,[])
 def success(self,changes=None):
  d=DB(changes); i,t,f,u=acquire(lambda:d,5); self.assertEqual((i,len(t),f),(5,32,1)); self.assertEqual((d.commits,d.rollbacks,d.closed),(1,0,True)); self.assertEqual(d.writes[0][:2],(t,u)); return u
 def renewal(self,personal=True):
  return {'FROM task_notification_outbox ':{'offer_generation':1,'generation_type':'REASSIGNMENT','event_type':'DRIVER_REASSIGNMENT_OFFER'},'FROM task_offer_generations ':{'generation_type':'REASSIGNMENT'},'FROM task_offers ':{'offer_generation':1},'FROM task_driver_cancellations ': {'id':10} if personal else None}
 def test_initial(self): self.success()
 def test_offline(self): self.success({'FROM workers ':{'availability_status':'OFFLINE'}})
 def test_suspended(self): self.reject({'FROM workers ':{'approval_status':'SUSPENDED'}})
 def test_busy(self): self.reject({'FROM workers ':{'availability_status':'BUSY'}})
 def test_user(self): self.reject({'FROM users ':{'status':'DISABLED'}})
 def test_vendor(self): self.reject({'FROM vendors ':{'status':'SUSPENDED'}})
 def test_membership(self): self.reject({'FROM vendor_workers ':None})
 def test_assignment(self): self.reject({'active_task_id=':{'id':2}})
 def test_worker_assignment(self): self.reject({'active_worker_id=':{'id':2}})
 def test_renewal(self): self.success(self.renewal())
 def test_missing_evidence(self): self.reject({**self.renewal(),'FROM task_reassignment_authority_evidence ':None})
 def test_mismatch(self): self.reject({**self.renewal(),'FROM task_reassignment_authority_evidence ':{'reason':'wrong'}})
 def test_personal_expiry(self): self.reject({**self.renewal(),'FROM task_reassignment_authorizations ':{'status':'EXPIRED'}})
 def test_other_expiry(self): self.success({**self.renewal(False),'FROM task_reassignment_authorizations ':{'status':'EXPIRED'}})
 def test_continuation(self): self.success({'FROM task_notification_outbox ':{'generation_type':'CONTINUATION','event_type':'DRIVER_CONTINUATION_OFFER'},'FROM task_offer_generations ':{'generation_type':'CONTINUATION'}})
 def test_bad_continuation(self): self.reject({'FROM task_notification_outbox ':{'generation_type':'CONTINUATION','event_type':'DRIVER_CONTINUATION_OFFER'},'FROM task_offer_generations ':{'generation_type':'CONTINUATION'},'FROM gas_filling_sessions ':{'session_status':'CANCELLED'}})
 def test_conflict(self): self.reject(update=0)
 def test_unknown_commit(self):
  d=DB(fail=True)
  with self.assertRaises(OutcomeUnknown): acquire(lambda:d,5)
  self.assertEqual((d.commits,d.rollbacks,d.closed),(1,0,True))
if __name__=='__main__': unittest.main(verbosity=2)
TESTPY
python3 -I -B -c 'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("test_v2.py",run_name="__main__")' 2>&1 | tee regression.log
sha256sum preparation.py lease_policy.py lease_adapter.py lease_adapter_v2.py test_v2.py regression.log > SHA256SUMS
sha256sum -c SHA256SUMS
echo "Evidence: $OUT"
echo 'Mock only; database connections NONE; SQL executed NONE; provider calls NONE; production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE'
