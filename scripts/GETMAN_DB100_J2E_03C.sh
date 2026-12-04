#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-notification-lease-adapter.9s4082Lc"
[[ -d "$SRC" && ! -L "$SRC" && -O "$SRC" && "$(realpath "$SRC")" == "$(realpath "$HOME")/getman-db100-notification-lease-adapter.9s4082Lc" ]]
OUT=$(mktemp -d "$HOME/getman-db100-notification-adapter-regression.XXXXXXXX")
for f in lease_policy.py lease_adapter.py; do
 [[ -f "$SRC/$f" && ! -L "$SRC/$f" && -O "$SRC/$f" ]]
 cp -- "$SRC/$f" "$OUT/$f"
done
cd "$OUT"
sha256sum -c <<'HASH'
6eb041c3ddc675d93abf36c2339a63881bd9cdf5a954b0d0a6b7f49603d80cb0  lease_policy.py
389badfd1be9179a4591ca092c5271e02af0ca067ca9829b8d9585707cdeca50  lease_adapter.py
HASH
cat > test_adapter.py <<'TESTPY'
import unittest
from datetime import datetime,timedelta
from lease_adapter import acquire,OutcomeUnknown,LeaseRejected
NOW=datetime(2026,1,1); END=NOW+timedelta(seconds=90)
class DB:
 def __init__(self,change=None,commit_fail=False,update=1):
  self.change=change or {}; self.commit_fail=commit_fail; self.update=update; self.commits=0; self.rollbacks=0; self.closed=False; self.writes=[]
 def cursor(self): return self
 def __enter__(self): return self
 def __exit__(self,*args): pass
 def begin(self): pass
 def commit(self):
  self.commits+=1
  if self.commit_fail: raise OSError('lost acknowledgement')
 def rollback(self): self.rollbacks+=1
 def close(self): self.closed=True
 def execute(self,sql,args=()):
  self.row=None; self.rows=[]
  if sql.startswith('SET '): return
  if sql.startswith('UPDATE '): self.writes.append(args); self.rowcount=self.update; return
  cases=[('JOIN task_notification_outbox',dict(task_id=1,outbox_id=2)),('FROM tasks ',dict(status='OFFERED',task_type='GAS_FILLING')),('FROM task_notification_outbox ',dict(task_id=1,offer_generation=0,generation_type='INITIAL',offer_id=3,recipient_user_id=4,status='PENDING',expires_at=END)),('FROM task_offer_generations ',dict(status='OPEN',generation_type='INITIAL')),('FROM task_offers ',dict(status='PENDING',expires_at=END)),('FROM notification_deliveries ',dict(id=5,outbox_id=2,endpoint_id=6,recipient_user_id=4,delivery_status='PENDING',fencing_version=0,lease_token=None,lease_expires_at=None,expires_at=END,next_attempt_at=NOW,attempt_count=0,max_attempts=3)),('FROM notification_endpoints ',dict(user_id=4,endpoint_status='ACTIVE',verified_at=NOW)),('UTC_TIMESTAMP(6) AS now',dict(now=NOW))]
  if 'FROM notification_delivery_attempts ' in sql: self.rows=self.change.get('attempts',[]); return
  for key,row in cases:
   if key in sql: self.row={**row,**self.change.get(key,{})}; return
  raise AssertionError(sql)
 def fetchone(self): return self.row
 def fetchall(self): return self.rows
class Tests(unittest.TestCase):
 def reject(self,change=None,update=1):
  d=DB(change,update=update)
  with self.assertRaises(LeaseRejected): acquire(lambda:d,5)
  self.assertEqual((d.commits,d.rollbacks,d.closed),(0,1,True))
 def test_success(self):
  d=DB(); i,t,f,u=acquire(lambda:d,5); self.assertEqual((i,len(t),f,u),(5,32,1,NOW+timedelta(seconds=60))); self.assertEqual((d.commits,d.rollbacks,d.closed),(1,0,True)); self.assertEqual(d.writes[0][:2],(t,u))
 def test_generation(self): self.reject({'FROM task_offer_generations ':{'status':'CLOSED'}})
 def test_endpoint(self): self.reject({'FROM notification_endpoints ':{'verified_at':None}})
 def test_recipient(self): self.reject({'FROM notification_endpoints ':{'user_id':99}})
 def test_expiry(self): self.reject({'FROM task_offers ':{'expires_at':NOW}})
 def test_unknown(self): self.reject({'attempts':[dict(attempt_status='OUTCOME_UNKNOWN',fencing_version=1)]})
 def test_success_history(self): self.reject({'attempts':[dict(attempt_status='SUCCEEDED',fencing_version=1)]})
 def test_busy(self): self.reject({'FROM notification_deliveries ':{'delivery_status':'PROCESSING','lease_expires_at':END}})
 def test_limit(self): self.reject({'FROM notification_deliveries ':{'attempt_count':3}})
 def test_update_conflict(self): self.reject(update=0)
 def test_commit_unknown(self):
  d=DB(commit_fail=True)
  with self.assertRaises(OutcomeUnknown): acquire(lambda:d,5)
  self.assertEqual((d.commits,d.rollbacks,d.closed),(1,0,True))
 def test_bounded_expiry(self):
  d=DB({'FROM task_offers ':{'expires_at':NOW+timedelta(seconds=5)}}); self.assertEqual(acquire(lambda:d,5)[3],NOW+timedelta(seconds=5))
if __name__=='__main__': unittest.main(verbosity=2)
TESTPY
python3 -I -B -c 'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("test_adapter.py",run_name="__main__")' 2>&1 | tee regression.log
sha256sum lease_policy.py lease_adapter.py test_adapter.py regression.log > SHA256SUMS
sha256sum -c SHA256SUMS
echo "Evidence: $OUT"
echo 'Mock only; database connections NONE; SQL executed NONE; production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE'
