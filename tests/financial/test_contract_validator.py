import unittest
from services.contracts.validator import validate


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
