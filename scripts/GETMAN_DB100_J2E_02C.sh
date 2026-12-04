#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-notification-preparation.JGX7BQmc"
[[ ! -L "$SRC" && -d "$SRC" && -O "$SRC" && ! -L "$SRC/preparation.py" && -f "$SRC/preparation.py" && -O "$SRC/preparation.py" ]]
[[ "$(realpath "$SRC")" == "$(realpath "$HOME")/getman-db100-notification-preparation.JGX7BQmc" ]]
OUT=$(mktemp -d "$HOME/getman-db100-notification-regression.XXXXXXXX")
cp -- "$SRC/preparation.py" "$OUT/preparation.py"
cd "$OUT"
printf '%s  preparation.py\n' 9843d5a97e2273b885b681486d147b2f0b9c506e18ea402c7e5905a15c60697a | sha256sum -c -
cat > test_preparation.py <<'PYTEST'
import unittest
from datetime import datetime,timedelta
from preparation import prepare,Rejected,OutcomeUnknown
N=datetime(2026,1,1); E=N+timedelta(minutes=30)
class DB:
 def __init__(self):
  self.rows=[dict(id=1,vendor_id=2,task_type='GAS_FILLING',status='OFFERED'),dict(status='PENDING',offer_generation=0,generation_type='INITIAL',event_type='DRIVER_INITIAL_OFFER',offer_id=3,driver_worker_id=4,recipient_user_id=5,created_at=N,expires_at=E),dict(status='OPEN',generation_type='INITIAL'),dict(task_id=1,driver_worker_id=4,offer_generation=0,status='PENDING',offered_at=N,expires_at=E),dict(id=4,user_id=5,worker_type='DRIVER',approval_status='APPROVED',availability_status='AVAILABLE'),dict(status='ACTIVE'),dict(status='APPROVED'),dict(id=6),None,None,dict(id=7,user_id=5,endpoint_status='ACTIVE',verified_at=N),None,dict(now=N),None]
  self.commits=0; self.rollbacks=0; self.inserts=[]; self.lastrowid=9; self.fail=False; self.unknown=False
 def cursor(self): return self
 def __enter__(self): return self
 def __exit__(self,*a): pass
 def execute(self,sql,args=()):
  if sql.startswith('INSERT'):
   if self.fail: raise RuntimeError('insert')
   self.inserts.append(args)
 def fetchone(self): return self.rows.pop(0)
 def begin(self): pass
 def commit(self):
  if self.unknown: raise RuntimeError('ack')
  self.commits+=1
 def rollback(self): self.rollbacks+=1
 def close(self): pass
class Tests(unittest.TestCase):
 def run_db(self,d): return prepare(lambda:d,1,8,7)
 def reject(self,i,k,v):
  d=DB(); d.rows[i][k]=v
  with self.assertRaises(Rejected): self.run_db(d)
  self.assertEqual((d.commits,d.rollbacks,d.inserts),(0,1,[]))
 def test_success(self):
  d=DB(); self.assertEqual(self.run_db(d),9); self.assertEqual(d.commits,1); self.assertEqual(d.inserts[0][2],5); self.assertEqual(d.inserts[0][-1],E)
 def test_offline(self):
  d=DB(); d.rows[4]['availability_status']='OFFLINE'; self.assertEqual(self.run_db(d),9)
 def test_generation(self): self.reject(2,'status','CLOSED')
 def test_worker(self): self.reject(4,'approval_status','SUSPENDED')
 def test_busy(self): self.reject(4,'availability_status','BUSY')
 def test_user(self): self.reject(5,'status','DISABLED')
 def test_vendor(self): self.reject(6,'status','SUSPENDED')
 def test_membership(self):
  d=DB(); d.rows[7]=None
  with self.assertRaises(Rejected): self.run_db(d)
  self.assertFalse(d.inserts)
 def test_endpoint(self): self.reject(10,'user_id',99)
 def test_expiry(self): self.reject(12,'now',E)
 def test_replay(self):
  d=DB(); d.rows[13]={'id':12}; self.assertEqual(self.run_db(d),12); self.assertEqual(d.rollbacks,1); self.assertFalse(d.inserts)
 def test_insert_failure(self):
  d=DB(); d.fail=True
  with self.assertRaises(RuntimeError): self.run_db(d)
  self.assertEqual(d.rollbacks,1)
 def test_unknown(self):
  d=DB(); d.unknown=True
  with self.assertRaises(OutcomeUnknown): self.run_db(d)
  self.assertEqual(d.rollbacks,0)
if __name__=='__main__': unittest.main(verbosity=2)
PYTEST
python3 -I -B -c 'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("test_preparation.py",run_name="__main__")' 2>&1 | tee regression.log
sha256sum preparation.py test_preparation.py regression.log > SHA256SUMS
sha256sum -c SHA256SUMS
echo "Evidence: $OUT"
echo 'Mock tests only; database connections NONE; SQL executed NONE; production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE'
