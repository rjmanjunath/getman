#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 -I - <<'PY'
from pathlib import Path
import hashlib,tempfile,subprocess,sys
home=Path.home()
inputs=[('getman-db100-contract-repository.iveb2hua/contract_repository.py','9e792b2b204c8b6e58800b44d5fd7f340247ba4eac8a422bf2df303bcd5815ec','contract_repository.py'),('getman-db100-contract-validation.rvhzyjfm/contract_validation.v1.candidate.py','62a0eceac3a8d543c96ee988ebbc535f71cabacd8ded79c30994403cccaa46e5','validator.py'),('getman-db100-contract-tx-v2.bjkp6ys3/transaction_v2.py','376b1dcec4443c72187b5fceb255b1ef7d219f8d085740263872fe371ae87250','transaction_v2.py')]
verified={}
for rel,digest,name in inputs:
    p=home/rel
    if p.is_symlink() or p.parent.is_symlink() or not p.is_file() or p.resolve()!=p: raise SystemExit('HOLD: unsafe source')
    data=p.read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest: raise SystemExit('HOLD: source hash mismatch')
    verified[name]=data
    print('PASS:',name)
out=Path(tempfile.mkdtemp(prefix='getman-db100-contract-writer.',dir=home))
source='''"""Offline candidate. No connection factory or production adapter supplied."""
import json, hashlib
from decimal import Decimal
from contract_repository import locked_contract
from validator import validate, number
from transaction_v2 import transaction

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)

def create(factory, auction_id, award_id, actor_id, trusted_terms, authorize, allocate_public_id):
    # All adapters are server-owned and must use this same transaction.
    # No client terms are accepted. Adapters must be independently certified.
    if type(actor_id) is not int or not 0 < actor_id < 2**64: raise ValueError('Invalid actor')
    with transaction(factory) as conn:
        with conn.cursor() as c:
            a,w,b=locked_contract(c,auction_id,award_id)
            if authorize(c,actor_id,a,w) is not True: raise ValueError('Unauthorized')
            t=trusted_terms(c,a,w,b)
            validate(a,w,b,t)
            if not isinstance(t['pricing_terms'],dict) or not isinstance(t['scope_terms'],dict): raise ValueError('Invalid JSON terms')
            pricing=canonical(t['pricing_terms']); scope=canonical(t['scope_terms'])
            target=None if t['target_percentage'] is None else format(number(t['target_percentage'],4,Decimal(100)),'.4f')
            quantity=None if t['contracted_quantity_kg'] is None else format(number(t['contracted_quantity_kg'],6,Decimal('999999999999.999999')),'.6f')
            amount=format(number(t['agreed_bid_amount'],4,Decimal('9999999999999999.9999')),'.4f')
            desc=t['scope_terms'].get('service_description')
            if a['auction_type']=='SERVICE' and (not isinstance(desc,str) or not desc.strip() or len(desc)>2000): raise ValueError('Invalid service scope')
            fields=(award_id,auction_id,b['vendor_id'],b['id'],a['auction_type'],t['completion_basis'],target,quantity,t['currency'],amount,pricing,scope)
            digest=hashlib.sha256(canonical(fields).encode()).digest()
            c.execute('SELECT id FROM tasks WHERE auction_id=%s FOR UPDATE',(auction_id,))
            if c.fetchone(): raise ValueError('Existing task: reconcile, do not recreate')
            c.execute('INSERT INTO device_task_slots (device_reference_id,task_type) VALUES (%s,%s) ON DUPLICATE KEY UPDATE device_reference_id=device_reference_id',(a['device_reference_id'],a['auction_type']))
            c.execute('SELECT reserved_task_id FROM device_task_slots WHERE device_reference_id=%s AND task_type=%s FOR UPDATE',(a['device_reference_id'],a['auction_type']))
            slot=c.fetchone()
            if not slot or slot['reserved_task_id'] is not None: raise ValueError('Device slot unavailable')
            public_id=allocate_public_id(c,a['auction_type'])
            if not isinstance(public_id,str) or not public_id.strip() or len(public_id)>40: raise ValueError('Invalid public ID')
            c.execute('INSERT INTO auction_contract_snapshots (award_id,auction_id,vendor_id,winning_bid_id,task_type,completion_basis,target_percentage,contracted_quantity_kg,currency,agreed_bid_amount,pricing_terms,scope_terms,contract_sha256,frozen_by_user_id,frozen_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6))',fields+(digest,actor_id))
            snapshot=c.lastrowid
            c.execute('INSERT INTO tasks (auction_id,award_id,vendor_id,task_type,contract_snapshot_id,public_id) VALUES (%s,%s,%s,%s,%s,%s)',(auction_id,award_id,b['vendor_id'],a['auction_type'],snapshot,public_id))
            task=c.lastrowid
            if a['auction_type']=='GAS_FILLING':
                c.execute('INSERT INTO gas_filling_contracts (task_id,vendor_id,completion_basis,target_percentage,contracted_quantity_kg,created_at,created_by_user_id) VALUES (%s,%s,%s,%s,%s,UTC_TIMESTAMP(6),%s)',(task,b['vendor_id'],t['completion_basis'],target,quantity,actor_id))
            else:
                c.execute('INSERT INTO service_task_details (task_id,vendor_id,service_description,created_at,updated_at) VALUES (%s,%s,%s,UTC_TIMESTAMP(6),UTC_TIMESTAMP(6))',(task,b['vendor_id'],desc))
            c.execute('UPDATE device_task_slots SET reserved_task_id=%s,reserved_auction_id=%s,reserved_at=UTC_TIMESTAMP(6) WHERE device_reference_id=%s AND task_type=%s AND reserved_task_id IS NULL',(task,auction_id,a['device_reference_id'],a['auction_type']))
            if c.rowcount!=1: raise ValueError('Reservation failed')
            c.execute('INSERT INTO task_events (task_id,actor_user_id,event_type,new_status,event_details) VALUES (%s,%s,%s,%s,%s)',(task,actor_id,'CONTRACT_TASK_CREATED','AWAITING_ASSIGNMENT',canonical({'snapshot_id':snapshot,'sha256':digest.hex()})))
            return task,snapshot
'''
tests='''import unittest
from unittest.mock import MagicMock
from contract_writer import create
class Tests(unittest.TestCase):
    def setup_case(self,kind='GAS_FILLING',busy=None,existing=None):
        conn=MagicMock(); c=conn.cursor.return_value.__enter__.return_value
        c.fetchone.side_effect=[dict(id=1,auction_type=kind,status='AWARDED',device_reference_id=8),dict(id=2,auction_id=1,winning_bid_id=3,winning_vendor_id=4,status='APPROVED'),dict(id=3,auction_id=1,vendor_id=4,status='SELECTED',bid_amount='100.00',currency_code='INR'),existing,dict(reserved_task_id=busy)]
        c.lastrowid=9;c.rowcount=1
        t=dict(task_type=kind,currency='INR',agreed_bid_amount='100',completion_basis='TARGET_PERCENTAGE' if kind=='GAS_FILLING' else 'SERVICE_SCOPE',target_percentage='80' if kind=='GAS_FILLING' else None,contracted_quantity_kg=None,pricing_terms={},scope_terms={'service_description':'Inspection'})
        return conn,c,t
    def run_case(self,conn,t,auth=True): return create(lambda:conn,1,2,5,lambda *a:t,lambda *a:auth,lambda *a:'TEST-20261127-000001')
    def test_gas(self):
        conn,c,t=self.setup_case(); self.assertEqual(self.run_case(conn,t),(9,9));conn.commit.assert_called_once();sql=[x.args[0] for x in c.execute.call_args_list];self.assertLess(next(i for i,s in enumerate(sql) if s.startswith('INSERT INTO auction_contract_snapshots')),next(i for i,s in enumerate(sql) if s.startswith('INSERT INTO tasks')));self.assertTrue(any('INSERT INTO gas_filling_contracts' in s for s in sql))
    def test_service(self):
        conn,c,t=self.setup_case('SERVICE');self.run_case(conn,t);self.assertTrue(any('INSERT INTO service_task_details' in x.args[0] for x in c.execute.call_args_list))
    def test_busy(self):
        conn,c,t=self.setup_case(busy=99)
        with self.assertRaises(ValueError):self.run_case(conn,t)
        conn.rollback.assert_called_once();conn.commit.assert_not_called()
    def test_duplicate(self):
        conn,c,t=self.setup_case(existing={'id':99})
        with self.assertRaises(ValueError):self.run_case(conn,t)
        conn.commit.assert_not_called()
    def test_unauthorized(self):
        conn,c,t=self.setup_case()
        with self.assertRaises(ValueError):self.run_case(conn,t,False)
        conn.commit.assert_not_called()
    def test_amount(self):
        conn,c,t=self.setup_case();t['agreed_bid_amount']='101'
        with self.assertRaises(ValueError):self.run_case(conn,t)
        conn.commit.assert_not_called()
    def test_reservation_failure(self):
        conn,c,t=self.setup_case();c.rowcount=0
        with self.assertRaises(ValueError):self.run_case(conn,t)
        conn.rollback.assert_called_once();conn.commit.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)
'''
for name,data in verified.items(): (out/name).write_bytes(data)
for name,data in [('contract_writer.py',source),('test_contract_writer.py',tests)]:
    compile(data,name,'exec');(out/name).write_text(data)
subprocess.run([sys.executable,'-B','test_contract_writer.py'],cwd=out,check=True)
for p in sorted(out.iterdir()):print(p.name,hashlib.sha256(p.read_bytes()).hexdigest())
print('Candidate workspace:',out)
print('Mock tests: 7/7 PASS; actual SQL tests: NONE; adapters and immutability: PENDING')
print('Database connections: NONE; Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE')
PY
