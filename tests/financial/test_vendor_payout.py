import unittest
from decimal import Decimal as D
from unittest.mock import Mock
from services.payouts.reservation import reserve, amount, OutcomeUnknown
from services.payouts.authorization import approve
from services.payouts.attempt import prepare
from services.payouts.outcome import transition
from services.payouts.release import release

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
