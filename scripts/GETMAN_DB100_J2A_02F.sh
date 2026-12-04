#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 - <<'PY'
from pathlib import Path
import hashlib, tempfile, subprocess, sys
home=Path.home()
for rel, digest in [('getman-db100-contract-repository.iveb2hua/contract_repository.py','9e792b2b204c8b6e58800b44d5fd7f340247ba4eac8a422bf2df303bcd5815ec'),('getman-db100-contract-validation.rvhzyjfm/contract_validation.v1.candidate.py','62a0eceac3a8d543c96ee988ebbc535f71cabacd8ded79c30994403cccaa46e5')]:
    p=home/rel
    if p.is_symlink() or p.parent.is_symlink() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest: raise SystemExit('HOLD: source integrity failure')
    print('PASS:',p.name)
out=Path(tempfile.mkdtemp(prefix='getman-db100-contract-tx-v2.',dir=home))
source='''from contextlib import contextmanager

class CommitOutcomeUnknown(RuntimeError):
    pass

@contextmanager
def transaction(factory):
    conn = factory()
    primary = None
    try:
        conn.begin()
        yield conn
        try:
            conn.commit()
        except BaseException as exc:
            raise CommitOutcomeUnknown("Commit outcome requires reconciliation; do not retry blindly") from exc
    except BaseException as exc:
        primary = exc
        try:
            conn.rollback()
        except BaseException as cleanup:
            exc.add_note("Rollback failed: " + type(cleanup).__name__)
        raise
    finally:
        try:
            conn.close()
        except BaseException as cleanup:
            if primary is not None:
                primary.add_note("Close failed: " + type(cleanup).__name__)
            else:
                # Commit succeeded; cleanup failure must not imply rollback.
                import warnings
                warnings.warn("Connection close failed after commit", RuntimeWarning)
'''
tests='''import unittest
from unittest.mock import Mock
from transaction_v2 import transaction, CommitOutcomeUnknown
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
'''
for name, content in [('transaction_v2.py',source),('test_transaction_v2.py',tests)]:
    compile(content,name,'exec'); (out/name).write_text(content)
subprocess.run([sys.executable,'-B','test_transaction_v2.py'],cwd=out,check=True)
for p in sorted(out.iterdir()): print(p.name,hashlib.sha256(p.read_bytes()).hexdigest())
print('Candidate workspace:',out)
print('Mock tests: 6/6 PASS; actual SQL tests: NONE')
print('Database connections: NONE; Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE')
PY
