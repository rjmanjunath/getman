#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 - <<'PY'
import hashlib, os, tempfile, pathlib, subprocess, sys
p=pathlib.Path.home()/'getman-db100-contract-validation.rvhzyjfm/contract_validation.v1.candidate.py'
assert not any(x.is_symlink() for x in (p,*p.parents)) and p.is_file() and p.stat().st_uid==os.getuid()
assert hashlib.sha256(p.read_bytes()).hexdigest()=='62a0eceac3a8d543c96ee988ebbc535f71cabacd8ded79c30994403cccaa46e5'
out=pathlib.Path(tempfile.mkdtemp(prefix='getman-db100-contract-repository.',dir=pathlib.Path.home()))
source='''from contextlib import contextmanager

@contextmanager
def transaction(factory):
    # Factory must return a fresh, dedicated, verified connection.
    conn = factory()
    try:
        conn.begin()
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()

def locked_contract(cursor, auction_id, award_id):
    # Dict cursor required; caller owns transaction.
    if any(type(x) is not int or not 0 < x < 2**64 for x in (auction_id, award_id)):
        raise ValueError("Invalid identity")
    cursor.execute("SELECT id, auction_type, status, device_reference_id FROM auctions WHERE id=%s FOR UPDATE", (auction_id,))
    auction = cursor.fetchone()
    if not auction:
        raise ValueError("Auction missing")
    cursor.execute("SELECT id, auction_id, winning_bid_id, winning_vendor_id, status FROM auction_awards WHERE id=%s AND auction_id=%s FOR UPDATE", (award_id, auction_id))
    award = cursor.fetchone()
    if not award or award["status"] != "APPROVED" or auction["status"] != "AWARDED":
        raise ValueError("Unapproved award")
    cursor.execute("SELECT id, auction_id, vendor_id, status, bid_amount, currency_code, pricing_details FROM auction_bids WHERE id=%s AND auction_id=%s AND vendor_id=%s FOR UPDATE", (award["winning_bid_id"], auction_id, award["winning_vendor_id"]))
    bid = cursor.fetchone()
    if not bid or bid["status"] != "SELECTED":
        raise ValueError("Winning bid missing or unselected")
    return auction, award, bid
'''
tests='''import unittest
from unittest.mock import Mock
from contract_repository import transaction, locked_contract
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
'''
for name,data in [('contract_repository.py',source),('test_contract_repository.py',tests)]:
    compile(data,name,'exec'); (out/name).write_text(data)
subprocess.run([sys.executable,'-B','test_contract_repository.py'],cwd=out,check=True)
for name in ('contract_repository.py','test_contract_repository.py'):
    print(name,hashlib.sha256((out/name).read_bytes()).hexdigest())
print('Candidate workspace:',out)
print('Mock tests: 6/6 PASS; actual SQL tests: NONE')
print('Database connections: NONE; Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE')
PY
