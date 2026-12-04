#!/bin/bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-evidence.1rU3S7FK"
PY="$HOME/getman/venv/bin/python"
[ -x "$PY" ]
[ "$(realpath "$SRC")" = "$SRC" ]
[ -f "$SRC/final_approval.py" ] && [ ! -L "$SRC/final_approval.py" ]
printf '%s  %s\n' 'af2c6ab85fbf816e46ff5014c3a01d00be2957ff5b53db0cf93068680f047c09' "$SRC/final_approval.py" | sha256sum -c -
[ -f "$SRC/evidence.py" ] && [ ! -L "$SRC/evidence.py" ]
printf '%s  %s\n' '8215d198f74e95657193a5a54d511cfb2b3566861f5d8599ce8be5b4ed7b082b' "$SRC/evidence.py" | sha256sum -c -
OUT=$(mktemp -d "$HOME/getman-db100-evidence-v2.XXXXXXXX")
cd "$OUT"
cp "$SRC/final_approval.py" .
cat > evidence.py <<'PY'
"""Offline verifier candidate. Requires shared parent-task lock protocol.
Digest format v1 is proposed, not a migration of existing evidence hashes.
External storage and service scope checks must be trusted server adapters.
"""
import hashlib,json
from decimal import Decimal
from datetime import datetime
from final_approval import require

def canonical(x):
    if isinstance(x,Decimal): return format(x,'f')
    if isinstance(x,bytes): return x.hex()
    if isinstance(x,datetime): return x.isoformat(timespec='microseconds')
    raise TypeError(type(x).__name__)

def fingerprint(manifest):
    return hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(',',':'),default=canonical).encode()).digest()

def verify(c,t,e,f,storage_check,scope_check,quantity_check):
    task=t['id']; snapshot=e['id']
    def rows(sql,args):
        c.execute(sql,args); return list(c.fetchall())
    def photos(table,p):
        result=rows('SELECT * FROM '+table+' WHERE proof_id=%s ORDER BY photo_number FOR UPDATE',(p['id'],))
        require(bool(result),'missing photo')
        for x in result:
            require(x['file_size_bytes']>0 and x['verified_at'] is not None and x['verified_at']>=x['stored_at'] and storage_check(x) is True,'unverified photo')
        return result
    assignments=rows('SELECT * FROM task_assignments WHERE task_id=%s ORDER BY id FOR UPDATE',(task,))
    require(not any(a['status']=='ACTIVE' for a in assignments),'active assignment')
    completed={a['id']:a for a in assignments if a['status']=='COMPLETED'}
    require(bool(completed),'no completed assignment')
    manifest={'version':'getman-evidence-v1','task':task,'snapshot':snapshot,'contract':f['id'],'items':[]}
    ids=[]
    if t['task_type']=='GAS_FILLING':
        sessions=rows('SELECT * FROM gas_filling_sessions WHERE task_id=%s ORDER BY session_number FOR UPDATE',(task,))
        require(all(s['session_status'] in ('PROOF_SUBMITTED','CANCELLED') for s in sessions),'unfinished session')
        done=[s for s in sessions if s['session_status']=='PROOF_SUBMITTED']
        require(bool(done) and {s['assignment_id'] for s in done}==set(completed),'session coverage')
        quantity=Decimal(0); last=None; quantity_refs=set()
        for s in done:
            require(completed[s['assignment_id']]['worker_id']==s['driver_worker_id'],'driver mismatch')
            for stage in ('BEFORE','AFTER'):
                proofs=rows('SELECT * FROM gas_filling_proofs WHERE session_id=%s AND proof_stage=%s ORDER BY revision_number DESC FOR UPDATE',(s['id'],stage))
                require(bool(proofs),'missing proof'); p=proofs[0]
                require(p['task_id']==task and p['driver_worker_id']==s['driver_worker_id'],'proof identity')
                ids.append(p['id']); manifest['items'].append({'proof':p,'photos':photos('gas_filling_photos',p)})
                if stage=='AFTER':
                    last=p['gas_percentage']
                    if f['completion_basis']=='CONTRACTED_QUANTITY':
                        require(p['delivered_quantity_kg'] is not None and bool(p['quantity_source_ref']),'missing quantity')
                        require(p['delivered_quantity_kg']>=0 and quantity_check(f,s,p) is True,'quantity provenance unverified')
                        require(p['quantity_source_ref'] not in quantity_refs,'duplicate quantity source')
                        quantity_refs.add(p['quantity_source_ref'])
                        quantity+=p['delivered_quantity_kg']
        if f['completion_basis']=='TARGET_PERCENTAGE': require(last>=f['target_percentage'],'target not achieved')
        elif f['completion_basis']=='CONTRACTED_QUANTITY': require(quantity>=f['contracted_quantity_kg'],'quantity not achieved')
        else: require(False,'basis')
        table='task_evidence_snapshot_proofs'; other='task_evidence_snapshot_service_proofs'
    elif t['task_type']=='SERVICE':
        require(f['completion_basis']=='SERVICE_SCOPE','basis')
        for aid,a in sorted(completed.items()):
            proofs=rows('SELECT * FROM service_task_proofs WHERE assignment_id=%s ORDER BY revision_number DESC FOR UPDATE',(aid,))
            require(bool(proofs),'missing service proof'); p=proofs[0]
            require(p['task_id']==task and p['technician_worker_id']==a['worker_id'],'technician mismatch')
            images=photos('service_task_photos',p)
            require({'BEFORE','AFTER'}<={x['evidence_category'] for x in images},'service photos incomplete')
            ids.append(p['id']); manifest['items'].append({'proof':p,'photos':images})
        require(scope_check(f,manifest) is True,'service scope unverified')
        table='task_evidence_snapshot_service_proofs'; other='task_evidence_snapshot_proofs'
    else: require(False,'task type')
    mapped=rows('SELECT proof_id FROM '+table+' WHERE snapshot_id=%s AND task_id=%s FOR UPDATE',(snapshot,task))
    require(sorted(ids)==sorted(x['proof_id'] for x in mapped),'snapshot proof mismatch')
    require(not rows('SELECT proof_id FROM '+other+' WHERE snapshot_id=%s FOR UPDATE',(snapshot,)),'mixed evidence')
    require(fingerprint(manifest)==e['evidence_sha256'],'evidence digest mismatch')
    return True

def adapter(storage_check,scope_check,quantity_check):
    return lambda c,t,e,f: verify(c,t,e,f,storage_check,scope_check,quantity_check)
PY
cat > test_evidence.py <<'PY'
import unittest
from decimal import Decimal as D
from datetime import datetime
from evidence import verify,fingerprint
from final_approval import Rejected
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
PY
"$PY" -B test_evidence.py 2>&1 | tee regression.log
sha256sum final_approval.py evidence.py test_evidence.py regression.log > SHA256SUMS
sha256sum -c SHA256SUMS
printf '%s\n' "Candidate: $OUT" 'Mock evidence tests only; no database connections or SQL executed on a database' 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
