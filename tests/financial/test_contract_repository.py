import unittest
from unittest.mock import Mock
from services.contracts.contract_repository import transaction, locked_contract
class Tests(unittest.TestCase):
    def test_commit(self):
        c=Mock()
        with transaction(lambda:c) as actual: self.assertIs(actual,c)
        c.begin.assert_called_once(); c.commit.assert_called_once(); c.close.assert_called_once(); c.rollback.assert_not_called()
    def test_rollback(self):
        c=Mock()
        with self.assertRaises(ValueError):
            with transaction(lambda:c): raise ValueError()
        c.rollback.assert_called_once(); c.commit.assert_not_called(); c.close.assert_called_once()
    def test_commit_failure(self):
        c=Mock(); c.commit.side_effect=RuntimeError()
        with self.assertRaises(RuntimeError):
            with transaction(lambda:c): pass
        c.rollback.assert_called_once(); c.close.assert_called_once()
    def test_lock_order(self):
        c=Mock(); c.fetchone.side_effect=[dict(status='AWARDED'),dict(status='APPROVED',winning_bid_id=3,winning_vendor_id=4),dict(status='SELECTED')]
        locked_contract(c,1,2)
        self.assertEqual([x.args[1] for x in c.execute.call_args_list],[(1,),(2,1),(3,1,4)])
        self.assertTrue(all('FOR UPDATE' in x.args[0] for x in c.execute.call_args_list))
    def test_missing(self):
        c=Mock(); c.fetchone.return_value=None
        with self.assertRaises(ValueError): locked_contract(c,1,2)
        self.assertEqual(c.execute.call_count,1)
    def test_invalid_id(self):
        c=Mock()
        with self.assertRaises(ValueError): locked_contract(c,True,2)
        c.execute.assert_not_called()
if __name__=='__main__': unittest.main(verbosity=2)
