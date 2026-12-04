#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[ "$(id -u)" -ne 0 ] || exit 1
SRC="$HOME/getman-db100-payment-allocation.DoCToxTc"
[ -d "$SRC" ] && [ ! -L "$SRC" ] && [ "$(realpath "$SRC")" = "$SRC" ]
[ -f "$SRC/allocation.py" ] && [ ! -L "$SRC/allocation.py" ]
printf '%s  %s\n' '0125d324b723e133a33b1a514fd56df9b326713b5d5f99a7dd27860afb03c5c4' "$SRC/allocation.py" | sha256sum -c -
OUT=$(mktemp -d "$HOME/getman-db100-payment-regression.XXXXXXXX")
cp -- "$SRC/allocation.py" "$OUT/allocation.py"
cat > "$OUT/test_allocation.py" <<'PY'
import unittest
from decimal import Decimal as D
from allocation import allocate, OutcomeUnknown
class DB:
    def __init__(self):
        self.p=dict(payment_status='VERIFIED',verified_at=1,customer_id=2,currency='INR',amount=D('100'))
        self.i=dict(invoice_status='ISSUED',customer_id=2,currency='INR',grand_total=D('80'))
        self.used=D('20'); self.paid=D('10'); self.old=None; self.block=''; self.writes=[]; self.commits=0; self.rollbacks=0; self.lastrowid=42; self.failcommit=False; self.failevent=False
    def cursor(self): return self
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def begin(self): pass
    def close(self): pass
    def rollback(self): self.rollbacks+=1
    def commit(self):
        self.commits+=1
        if self.failcommit: raise OSError('lost acknowledgement')
    def fetchone(self): return self.row
    def execute(self,s,a=()):
        self.row=None
        if s.startswith('SET '): return
        if s.startswith('INSERT '):
            if 'payment_events' in s and self.failevent: raise RuntimeError('event failure')
            self.writes.append((s,a)); return
        if 'FROM payment_allocations WHERE allocated_by' in s: self.row=self.old
        elif 'FROM payments WHERE' in s: self.row=self.p
        elif 'FROM invoices WHERE' in s: self.row=self.i
        elif 'SUM(amount)' in s: self.row={'total':self.used if 'WHERE payment_id' in s else self.paid}
        elif any(x in s for x in ('FROM payment_refunds','FROM payment_allocation_reversals','FROM invoice_adjustments')): self.row={'id':1} if self.block and self.block in s else None
        elif any(x in s for x in ('FROM users','FROM auth_user_revisions','FROM auth_sessions','FROM user_roles')): self.row=None if self.block and self.block in s else {'id':1}
        else: raise AssertionError(s)
class Tests(unittest.TestCase):
    def setUp(self): self.db=DB()
    def call(self,amount=D('30')): return allocate(lambda:self.db,1,'session',2,3,amount,'request')
    def reject(self,msg,amount=D('30')):
        with self.assertRaisesRegex(ValueError,msg): self.call(amount)
        self.assertEqual(self.db.writes,[]); self.assertEqual(self.db.commits,0)
    def test_success(self):
        self.assertEqual(self.call(),42); self.assertEqual(len(self.db.writes),2); self.assertEqual(self.db.commits,1)
    def test_amount(self): self.reject('amount',D('0.00001'))
    def test_session(self): self.db.block='FROM auth_sessions'; self.reject('session')
    def test_role(self): self.db.block='FROM user_roles'; self.reject('role')
    def test_unverified(self): self.db.p['payment_status']='PENDING'; self.reject('payment')
    def test_customer(self): self.db.i['customer_id']=9; self.reject('invoice identity')
    def test_currency(self): self.db.i['currency']='USD'; self.reject('invoice identity')
    def test_draft(self): self.db.i['invoice_status']='DRAFT'; self.reject('invoice identity')
    def test_payment_limit(self): self.db.used=D('90'); self.reject('payment balance')
    def test_invoice_limit(self): self.db.paid=D('70'); self.reject('invoice balance')
    def test_history(self):
        for table in ('payment_refunds','payment_allocation_reversals','invoice_adjustments'):
            self.db=DB(); self.db.block='FROM '+table; self.reject('review')
    def test_replay(self):
        self.call(); digest=self.db.writes[0][1][6]; self.db=DB(); self.db.old={'id':42,'request_fingerprint':digest}; self.assertEqual(self.call(),42); self.assertEqual(self.db.writes,[]); self.assertEqual(self.db.commits,0)
        self.reject('changed request',D('31'))
    def test_event_failure(self):
        self.db.failevent=True
        with self.assertRaisesRegex(RuntimeError,'event failure'): self.call()
        self.assertEqual(self.db.rollbacks,1); self.assertEqual(self.db.commits,0)
    def test_unknown(self):
        self.db.failcommit=True
        with self.assertRaises(OutcomeUnknown): self.call()
        self.assertEqual(self.db.commits,1); self.assertEqual(self.db.rollbacks,0)
if __name__=='__main__': unittest.main(verbosity=2)
PY
(cd "$OUT"; python3 -I -c 'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("test_allocation.py",run_name="__main__")' 2>&1 | tee regression.log; sha256sum allocation.py test_allocation.py regression.log > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Evidence: $OUT"
echo 'Mock tests only; database connections NONE; SQL execution NONE; production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE'
