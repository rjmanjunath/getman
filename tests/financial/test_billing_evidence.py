import unittest
from decimal import Decimal as D
from datetime import datetime
from services.billing.evidence import verify,fingerprint
from services.billing.final_approval import Rejected
class Cursor:
    def __init__(self, data): self.data=data
    def execute(self,sql,args):
        table=sql.split(' FROM ')[1].split()[0]
        self.result=self.data.get((table,args),[])
    def fetchall(self): return self.result
class Tests(unittest.TestCase):
    def setUp(self):
        self.t={'id':1,'task_type':'GAS_FILLING'}; self.e={'id':2}; self.f={'id':3,'completion_basis':'CONTRACTED_QUANTITY','contracted_quantity_kg':D(10)}
        self.data={}; self.items=[]; self.ids=[]; self.now=datetime(2026,1,1)
        self.data['task_assignments',(1,)]=[{'id':i,'worker_id':i,'status':'COMPLETED'} for i in (1,2)]
        self.data['gas_filling_sessions',(1,)]=[{'id':i,'assignment_id':i,'driver_worker_id':i,'session_status':'PROOF_SUBMITTED'} for i in (1,2)]
        for i in (1,2):
            for j,stage in enumerate(('BEFORE','AFTER')):
                k=i*10+j; p={'id':k,'task_id':1,'driver_worker_id':i,'gas_percentage':D(80),'delivered_quantity_kg':D(5),'quantity_source_ref':str(k)}
                photos=[{'file_size_bytes':1,'verified_at':self.now,'stored_at':self.now}]
                self.data['gas_filling_proofs',(i,stage)]=[p]; self.data['gas_filling_photos',(k,)]=photos
                self.items.append({'proof':p,'photos':photos}); self.ids.append(k)
        self.data['task_evidence_snapshot_proofs',(2,1)]=[{'proof_id':k} for k in self.ids]
        self.seal()
    def seal(self): self.e['evidence_sha256']=fingerprint({'version':'getman-evidence-v1','task':1,'snapshot':2,'contract':3,'items':self.items})
    def run_check(self,quantity=True,storage=True): return verify(Cursor(self.data),self.t,self.e,self.f,lambda p:storage,lambda *a:True,lambda *a:quantity)
    def test_multi(self): self.assertTrue(self.run_check())
    def test_quantity_unverified(self):
        with self.assertRaises(Rejected): self.run_check(quantity=False)
    def test_duplicate_quantity(self):
        self.items[3]['proof']['quantity_source_ref']=self.items[1]['proof']['quantity_source_ref']; self.seal()
        with self.assertRaises(Rejected): self.run_check()
    def test_short_quantity(self):
        self.f['contracted_quantity_kg']=D(11)
        with self.assertRaises(Rejected): self.run_check()
    def test_photo(self):
        with self.assertRaises(Rejected): self.run_check(storage=False)
    def test_unverified_photo(self):
        self.items[0]['photos'][0]['verified_at']=None
        with self.assertRaises(Rejected): self.run_check()
    def test_snapshot(self):
        self.data['task_evidence_snapshot_proofs',(2,1)].pop()
        with self.assertRaises(Rejected): self.run_check()
    def test_digest(self):
        self.e['evidence_sha256']=bytes(32)
        with self.assertRaises(Rejected): self.run_check()
    def test_target(self):
        self.f.update(completion_basis='TARGET_PERCENTAGE',target_percentage=D(80)); self.assertTrue(self.run_check())
        self.f['target_percentage']=D(81)
        with self.assertRaises(Rejected): self.run_check()
if __name__=='__main__': unittest.main(verbosity=2)
