import unittest
from unittest.mock import patch
from pymysql.err import OperationalError
from services.payouts.reservation import OutcomeUnknown
from services.payouts.retry import reserve_with_retry
class Tests(unittest.TestCase):
    def call(self): return reserve_with_retry(None,1,'s',1,'INR','PAYOUT-20261127-000001',[1])
    def check(self, effects, count, error=None):
        with patch('services.payouts.retry.reserve',side_effect=effects) as m:
            if error:
                with self.assertRaises(error): self.call()
            else: self.assertEqual(self.call(),7)
            self.assertEqual(m.call_count,count)
            self.assertTrue(all(c.args[-1]==(1,) for c in m.call_args_list))
    def test_success(self): self.check([7],1)
    def test_deadlock(self): self.check([OperationalError(1213,'deadlock'),7],2)
    def test_bound(self): self.check([OperationalError(1213,'deadlock')]*3,3,OperationalError)
    def test_timeout(self): self.check([OperationalError(1205,'timeout')],1,OperationalError)
    def test_unknown(self): self.check([OutcomeUnknown('uncertain')],1,OutcomeUnknown)
    def test_validation(self): self.check([ValueError('reserved')],1,ValueError)
    def test_wrong_exception(self): self.check([RuntimeError(1213)],1,RuntimeError)
if __name__=='__main__': unittest.main(verbosity=2)
