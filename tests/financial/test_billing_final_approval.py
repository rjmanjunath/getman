import unittest
from decimal import Decimal
from services.billing.final_approval import finalize, Rejected, CommitUnknown
from services.billing.evidence import verify, fingerprint
class Cursor:
    def __init__(self, db): self.db=db; self.rowcount=1; self.lastrowid=10
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def execute(self,sql,args):
        self.db.calls.append(sql)
        if self.db.fail and self.db.fail in sql: raise RuntimeError('injected')
        self.rows=[]
        for key,value in self.db.rows.items():
            if key in sql: self.rows=list(value); break
        if sql.startswith('INSERT'): self.lastrowid+=1
    def fetchone(self): return self.rows[0] if self.rows else None
    def fetchall(self): return self.rows
class DB:
    def __init__(self):
        self.calls=[]; self.fail=None; self.committed=False; self.rolled=False; self.unknown=False
        self.rows={'FROM users':[{'status':'ACTIVE'}], 'FROM auth_user_revisions':[{'authorization_revision':1}], 'FROM auth_sessions':[{'authorization_revision':1}], 'FROM user_roles':[{'role_id':1}], 'FROM tasks':[{'id':1,'auction_id':2,'vendor_id':3,'task_type':'GAS_FILLING','status':'AWAITING_FINAL_APPROVAL','contract_snapshot_id':4}], 'FROM auctions':[{'device_reference_id':5}], 'FROM device_task_slots':[{'reserved_task_id':1,'reserved_auction_id':2}], 'FROM task_evidence_snapshots':[{'id':6}], 'FROM task_approvals':[{'id':7}], 'FROM auction_contract_snapshots':[{'id':4,'agreed_bid_amount':Decimal('100.0000'),'currency':'INR'}]}
    def begin(self): pass
    def cursor(self): return Cursor(self)
    def commit(self):
        if self.unknown: raise OSError('lost')
        self.committed=True
    def rollback(self): self.rolled=True
    def close(self): pass
class Tests(unittest.TestCase):
    def run_writer(self,d,check=True): return finalize(lambda:d,1,'session',1,6,'request',lambda *a:check)
    def test_success(self):
        d=DB(); self.assertEqual(self.run_writer(d),(11,12)); self.assertTrue(d.committed); self.assertFalse(any('UPDATE workers' in x for x in d.calls))
    def test_service(self):
        d=DB(); d.rows['FROM tasks'][0]['task_type']='SERVICE'; self.run_writer(d); self.assertTrue(any('UPDATE service_task_details' in x for x in d.calls))
    def test_rejections(self):
        for key,field,value in [('FROM users','status','SUSPENDED'),('FROM auth_sessions','authorization_revision',2),('FROM tasks','status','COMPLETED'),('FROM device_task_slots','reserved_task_id',9),('FROM task_evidence_snapshots','id',9)]:
            with self.subTest(key=key):
                d=DB(); d.rows[key][0][field]=value
                with self.assertRaises(Rejected): self.run_writer(d)
                self.assertTrue(d.rolled); self.assertFalse(d.committed)
    def test_missing(self):
        for key in ('FROM auth_sessions','FROM user_roles','FROM task_approvals'):
            with self.subTest(key=key):
                d=DB(); d.rows[key]=[]
                with self.assertRaises(Rejected): self.run_writer(d)
                self.assertTrue(d.rolled)
    def test_evidence_rejection(self):
        d=DB()
        with self.assertRaises(Rejected): self.run_writer(d,False)
        self.assertTrue(d.rolled)
    def test_rollback(self):
        for point in ('INSERT INTO task_approvals','INSERT INTO vendor_payables','UPDATE tasks','UPDATE device_task_slots','INSERT INTO task_events'):
            with self.subTest(point=point):
                d=DB(); d.fail=point
                with self.assertRaises(RuntimeError): self.run_writer(d)
                self.assertTrue(d.rolled); self.assertFalse(d.committed)
    def test_unknown(self):
        d=DB(); d.unknown=True
        with self.assertRaises(CommitUnknown): self.run_writer(d)
        self.assertEqual(sum('INSERT INTO vendor_payables' in x for x in d.calls),1)
    def test_digest(self):
        self.assertEqual(fingerprint({'a':1,'b':2}),fingerprint({'b':2,'a':1})); self.assertNotEqual(fingerprint({'a':1}),fingerprint({'a':2}))
    def test_active_assignment(self):
        d=DB(); d.rows={'FROM task_assignments':[{'status':'ACTIVE'}]}
        with self.assertRaisesRegex(Rejected, 'active assignment'):
            verify(Cursor(d), {'id': 1}, {'id': 6}, {'id': 4},
                   lambda x: True, lambda *x: True, lambda *x: True)
if __name__=='__main__': unittest.main(verbosity=2)
