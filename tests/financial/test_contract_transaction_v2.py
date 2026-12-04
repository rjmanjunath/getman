import unittest
from unittest.mock import Mock
from services.contracts.transaction_v2 import transaction, CommitOutcomeUnknown
class Tests(unittest.TestCase):
    def test_success(self):
        c=Mock()
        with transaction(lambda:c): pass
        c.commit.assert_called_once(); c.rollback.assert_not_called(); c.close.assert_called_once()
    def test_body_failure(self):
        c=Mock()
        with self.assertRaises(ValueError):
            with transaction(lambda:c): raise ValueError()
        c.rollback.assert_called_once(); c.commit.assert_not_called()
    def test_unknown(self):
        c=Mock(); c.commit.side_effect=OSError()
        with self.assertRaises(CommitOutcomeUnknown):
            with transaction(lambda:c): pass
        c.close.assert_called_once()
    def test_cleanup_preserves_unknown(self):
        c=Mock(); c.commit.side_effect=OSError(); c.rollback.side_effect=OSError(); c.close.side_effect=OSError()
        with self.assertRaises(CommitOutcomeUnknown):
            with transaction(lambda:c): pass
    def test_begin_failure(self):
        c=Mock(); c.begin.side_effect=OSError()
        with self.assertRaises(OSError):
            with transaction(lambda:c): self.fail()
        c.commit.assert_not_called(); c.close.assert_called_once()
    def test_close_after_commit(self):
        c=Mock(); c.close.side_effect=OSError()
        with self.assertWarns(RuntimeWarning):
            with transaction(lambda:c): pass
        c.commit.assert_called_once(); c.rollback.assert_not_called()
if __name__=='__main__': unittest.main(verbosity=2)
