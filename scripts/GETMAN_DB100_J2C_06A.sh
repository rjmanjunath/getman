#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-payout-release.mBxvvL6v"
[[ -d "$SRC" && ! -L "$SRC" && "$(realpath "$SRC")" == "$(realpath "$HOME")/getman-db100-payout-release.mBxvvL6v" ]]
[[ -f "$SRC/reservation.py" && ! -L "$SRC/reservation.py" ]]
printf '%s  %s\n' b15c5819e10131cb3d4b7b86ca751e19f0b31e9f8eb350cac4186003a4f32002 "$SRC/reservation.py" | sha256sum -c -
[[ -f "$SRC/authorization.py" && ! -L "$SRC/authorization.py" ]]
printf '%s  %s\n' a37d2ee073172c172eed1f8f162b1d4ac10cffecf1b347187bdd18f21a857f3f "$SRC/authorization.py" | sha256sum -c -
[[ -f "$SRC/attempt.py" && ! -L "$SRC/attempt.py" ]]
printf '%s  %s\n' a60f145b0e3e0676346e1c02403a12717b3a82bf61ad4527841e09dafd21c4e9 "$SRC/attempt.py" | sha256sum -c -
[[ -f "$SRC/outcome.py" && ! -L "$SRC/outcome.py" ]]
printf '%s  %s\n' 8902b46add9b5351858435627368c8194536f607831aebc6c578681c9605dba7 "$SRC/outcome.py" | sha256sum -c -
[[ -f "$SRC/release.py" && ! -L "$SRC/release.py" ]]
printf '%s  %s\n' b5bcdd19e0a65fadbd525a98294346d72d7053edfa009fe547ad63a4105e8315 "$SRC/release.py" | sha256sum -c -
OUT=$(mktemp -d "$HOME/getman-db100-payout-regression.XXXXXXXX")
for f in reservation.py authorization.py attempt.py outcome.py release.py; do cp "$SRC/$f" "$OUT/$f"; done
cat > "$OUT/test_payout.py" <<'PY'
import unittest
from decimal import Decimal as D
from unittest.mock import Mock
from reservation import reserve, amount, OutcomeUnknown
from authorization import approve
from attempt import prepare
from outcome import transition
from release import release

class Cursor:
    def __init__(self, state='DRAFT', attempt='PREPARED', fail=None):
        self.state=state; self.attempt=attempt; self.fail=fail; self.writes=[]; self.rowcount=1; self.lastrowid=9
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def execute(self,s,args=()):
        self.s=s; self.args=args
        if s.startswith(('INSERT','UPDATE')):
            self.writes.append(s)
            if self.fail and self.fail in s: raise RuntimeError('injected write failure')
    def fetchone(self):
        s=self.s
        if 'FROM vendor_payouts' in s: return dict(id=9,vendor_id=3,currency='INR',gross_amount=D(10),net_amount=D(10),commission_amount=D(0),deduction_amount=D(0),payout_status=self.state,created_by_user_id=1,approved_by_user_id=2,approved_at=1,public_reference='PAYOUT-20261127-000001')
        if 'FROM vendor_payout_attempts' in s:
            return None if 'LIMIT 1' in s else dict(id=9,provider_code='TEST',idempotency_key='key',external_reference=None,attempt_status=self.attempt)
        if 'FROM vendor_payout_settlements' in s or 'active_payable_id' in s: return None
        if 'FROM vendor_payables' in s: return dict(id=7,vendor_id=3,currency='INR',gross_amount=D(10),commission_amount=D(0),task_id=5,contract_snapshot_id=6)
        return {'id':1}
    def fetchall(self):
        if 'FROM vendor_payout_attempts' in self.s: return [] if self.attempt is None else [dict(id=9,attempt_status=self.attempt)]
        return [dict(id=8,payable_id=7,vendor_id=3,currency='INR',gross_amount=D(10),net_amount=D(10),commission_amount=D(0),deduction_amount=D(0),released_at=None)]

class Tests(unittest.TestCase):
    def setup_conn(self,**kw):
        self.q=Cursor(**kw); self.c=Mock(); self.c.cursor.return_value=self.q; return lambda:self.c
    def test_reserve(self):
        self.assertEqual(reserve(self.setup_conn(),1,'s',3,'INR','PAYOUT-20261127-000001',[7]),9); self.c.commit.assert_called_once(); self.assertEqual(len(self.q.writes),3)
    def test_duplicate_input(self):
        f=Mock()
        with self.assertRaises(ValueError): reserve(f,1,'s',3,'INR','PAYOUT-20261127-000001',[7,7])
        f.assert_not_called()
    def test_amount(self):
        for x in [D(0),D('-1'),D('0.00001'),D('NaN'),1]:
            with self.assertRaises(ValueError): amount(x)
    def test_self_approval(self):
        with self.assertRaisesRegex(ValueError,'separate approver'): approve(self.setup_conn(),1,'s',9)
        self.c.rollback.assert_called_once(); self.assertFalse(self.q.writes)
    def test_approval(self):
        self.assertEqual(approve(self.setup_conn(),2,'s',9),9); self.c.commit.assert_called_once()
    def test_prepare(self):
        a,k=prepare(self.setup_conn(state='APPROVED'),2,'s',9,'TEST'); self.assertEqual(a,9); self.assertEqual(len(k),64); self.c.commit.assert_called_once()
    def test_submit(self):
        self.assertEqual(transition(self.setup_conn(state='APPROVED'),2,'s',9,9,'SUBMITTED'),'PROCESSING')
    def test_unknown(self):
        self.assertEqual(transition(self.setup_conn(state='PROCESSING',attempt='SUBMITTED'),2,'s',9,9,'OUTCOME_UNKNOWN'),'OUTCOME_UNKNOWN')
        self.assertFalse(any('settlements' in s for s in self.q.writes))
    def test_success(self):
        self.assertEqual(transition(self.setup_conn(state='OUTCOME_UNKNOWN',attempt='OUTCOME_UNKNOWN'),2,'s',9,9,'SUCCEEDED',lambda *a:('ref',b'x'*32)),'PAID'); self.assertTrue(any('INSERT INTO vendor_payout_settlements' in s for s in self.q.writes)); self.c.commit.assert_called_once()
    def test_unverified(self):
        with self.assertRaisesRegex(ValueError,'verified outcome'): transition(self.setup_conn(state='PROCESSING',attempt='SUBMITTED'),2,'s',9,9,'FAILED')
        self.assertFalse(self.q.writes)
    def test_release_blocked(self):
        for state,attempt in [('APPROVED','PREPARED'),('PROCESSING','SUBMITTED'),('OUTCOME_UNKNOWN','OUTCOME_UNKNOWN'),('PAID','SUCCEEDED'),('FAILED','SUCCEEDED')]:
            with self.assertRaises(ValueError): release(self.setup_conn(state=state,attempt=attempt),2,'s',9,'reason')
            self.assertFalse(self.q.writes)
    def test_release_failed(self):
        self.assertEqual(release(self.setup_conn(state='FAILED',attempt='FAILED'),2,'s',9,'reason'),'CANCELLED'); self.c.commit.assert_called_once()
    def test_rollback(self):
        with self.assertRaises(RuntimeError): transition(self.setup_conn(state='PROCESSING',attempt='SUBMITTED',fail='INSERT INTO vendor_payout_settlements'),2,'s',9,9,'SUCCEEDED',lambda *a:('ref',b'x'*32))
        self.c.rollback.assert_called_once(); self.c.commit.assert_not_called()
    def test_commit_unknown(self):
        f=self.setup_conn(); self.c.commit.side_effect=RuntimeError('lost acknowledgement')
        with self.assertRaises(OutcomeUnknown): approve(f,2,'s',9)
        self.c.rollback.assert_not_called()
if __name__=='__main__': unittest.main(verbosity=2)
PY
(cd "$OUT"; python3 -B -E -s test_payout.py 2>&1 | tee regression.log; sha256sum reservation.py authorization.py attempt.py outcome.py release.py test_payout.py regression.log > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Evidence: $OUT"
echo "Mock regression only; no database connections, SQL execution or provider calls"
echo "Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE"
