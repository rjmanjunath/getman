#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 - <<'PY'
from decimal import Decimal, InvalidOperation
import unittest
import re
import tempfile
from pathlib import Path
import hashlib

source = Path.home() / 'getman-db100-execution01/execution_candidate.sql'
if any(p.is_symlink() for p in (source,*source.parents)) or not source.is_file() or source.stat().st_uid != __import__('os').getuid():
    raise SystemExit('HOLD: Unsafe source')
if hashlib.sha256(source.read_bytes()).hexdigest() != '5cde892ba0c29840a0d80fd0e448bcf324d79403544134ebf967a94be4fee132':
    raise SystemExit('HOLD: Source integrity mismatch')
code = '''from decimal import Decimal
import re

def number(value, scale, maximum):
    if not isinstance(value, (str, Decimal, int)) or isinstance(value, bool):
        raise ValueError("Exact decimal required")
    d = Decimal(value)
    if not d.is_finite() or d < 0 or d > maximum or d != d.quantize(Decimal(1).scaleb(-scale)):
        raise ValueError("Invalid decimal")
    return d

def validate(auction, award, bid, terms):
    if award["status"] != "APPROVED" or auction["status"] != "AWARDED" or bid["status"] != "SELECTED":
        raise ValueError("Unapproved contract")
    if (award["auction_id"], bid["auction_id"], award["winning_bid_id"], award["winning_vendor_id"]) != (auction["id"], auction["id"], bid["id"], bid["vendor_id"]):
        raise ValueError("Identity mismatch")
    currency = bid["currency_code"]
    if not re.fullmatch(r"[A-Z]{3}", currency) or terms["currency"] != currency:
        raise ValueError("Currency mismatch")
    if number(bid["bid_amount"], 2, Decimal("999999999999.99")) != number(terms["agreed_bid_amount"], 4, Decimal("9999999999999999.9999")):
        raise ValueError("Amount mismatch")
    if terms["task_type"] != auction["auction_type"]:
        raise ValueError("Task type mismatch")
    basis, target, quantity = (terms[k] for k in ("completion_basis", "target_percentage", "contracted_quantity_kg"))
    if terms["task_type"] == "GAS_FILLING":
        if basis == "TARGET_PERCENTAGE" and quantity is None and target is not None and number(target,4,Decimal(100)) > 0:
            return True
        if basis == "CONTRACTED_QUANTITY" and target is None and quantity is not None and number(quantity,6,Decimal("999999999999.999999")) > 0:
            return True
    elif terms["task_type"] == "SERVICE" and basis == "SERVICE_SCOPE" and target is None and quantity is None:
        return True
    raise ValueError("Invalid completion basis")
'''
ns={}
exec(compile(code,'contract_validation.py','exec'),ns)
validate=ns['validate']
class Tests(unittest.TestCase):
    def setUp(self):
        self.a=dict(id=1,status='AWARDED',auction_type='GAS_FILLING')
        self.w=dict(status='APPROVED',auction_id=1,winning_bid_id=2,winning_vendor_id=3)
        self.b=dict(id=2,auction_id=1,vendor_id=3,status='SELECTED',currency_code='INR',bid_amount='100.00')
        self.t=dict(currency='INR',agreed_bid_amount='100.0000',task_type='GAS_FILLING',completion_basis='TARGET_PERCENTAGE',target_percentage='80',contracted_quantity_kg=None)
    def check(self): return validate(self.a,self.w,self.b,self.t)
    def test_valid(self): self.assertTrue(self.check())
    def test_invalid(self):
        for obj,key,value in [(self.w,'status','REVOKED'),(self.w,'auction_id',9),(self.w,'winning_bid_id',9),(self.w,'winning_vendor_id',9),(self.t,'currency','USD'),(self.t,'agreed_bid_amount','100.01'),(self.t,'task_type','SERVICE'),(self.t,'target_percentage','101'),(self.t,'target_percentage','0'),(self.t,'target_percentage','80.00001'),(self.t,'contracted_quantity_kg','1'),(self.b,'status','WITHDRAWN')]:
            with self.subTest(key=key,value=value):
                old=obj[key]; obj[key]=value
                try:
                    with self.assertRaises(ValueError): self.check()
                finally: obj[key]=old
    def test_quantity(self):
        self.t.update(completion_basis='CONTRACTED_QUANTITY',target_percentage=None,contracted_quantity_kg='12.123456'); self.assertTrue(self.check())
    def test_service(self):
        self.a['auction_type']='SERVICE'; self.t.update(task_type='SERVICE',completion_basis='SERVICE_SCOPE',target_percentage=None); self.assertTrue(self.check())
result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
if not result.wasSuccessful(): raise SystemExit('HOLD: Tests failed')
out=Path(tempfile.mkdtemp(prefix='getman-db100-contract-validation.',dir=Path.home()))
p=out/'contract_validation.v1.candidate.py'; p.write_text(code)
print('Candidate:',p)
print('SHA256:',hashlib.sha256(p.read_bytes()).hexdigest())
print('Offline tests: 4 methods including 12 negative subcases PASS')
print('Transaction handlers, trusted terms, immutability and SQL tests: PENDING')
print('Database connections: NONE; Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE')
PY
