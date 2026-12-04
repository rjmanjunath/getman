import unittest
from unittest.mock import MagicMock
from services.contracts.contract_writer import create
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
