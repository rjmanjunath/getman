#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-payout-regression.FJZfIxWG"
OUT=$(mktemp -d "$HOME/getman-db100-payout-retry.XXXXXXXX")
python3 - "$SRC" "$OUT" <<'PY'
import pathlib,sys,hashlib,shutil
src,out=map(pathlib.Path,sys.argv[1:]); home=pathlib.Path.home().resolve()
assert src.resolve()==src and src.parent==home and src.is_dir()
hashes={'reservation.py':'b15c5819e10131cb3d4b7b86ca751e19f0b31e9f8eb350cac4186003a4f32002','authorization.py':'a37d2ee073172c172eed1f8f162b1d4ac10cffecf1b347187bdd18f21a857f3f','attempt.py':'a60f145b0e3e0676346e1c02403a12717b3a82bf61ad4527841e09dafd21c4e9','outcome.py':'8902b46add9b5351858435627368c8194536f607831aebc6c578681c9605dba7','release.py':'b5bcdd19e0a65fadbd525a98294346d72d7053edfa009fe547ad63a4105e8315'}
for name,digest in hashes.items():
 p=src/name
 assert p.is_file() and not p.is_symlink() and p.resolve()==p
 assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,name
 shutil.copyfile(p,out/name); print(name+': OK')
PY
cat > "$OUT/retry.py" <<'PY'
from pymysql.err import OperationalError
from reservation import OutcomeUnknown, reserve, require

def reserve_with_retry(factory, actor, session, vendor, currency, reference, payable_ids):
    # Only the reservation writer: no external callbacks or provider effects.
    require(isinstance(payable_ids,(list,tuple)), 'payables')
    ids=tuple(payable_ids)
    for n in range(3):
        try:
            return reserve(factory,actor,session,vendor,currency,reference,ids)
        except OutcomeUnknown:
            raise
        except OperationalError as exc:
            if not exc.args or exc.args[0]!=1213 or n==2:
                raise
PY
cat > "$OUT/test_retry.py" <<'PY'
import unittest
from unittest.mock import patch
from pymysql.err import OperationalError
from reservation import OutcomeUnknown
from retry import reserve_with_retry
class Tests(unittest.TestCase):
    def call(self): return reserve_with_retry(None,1,'s',1,'INR','PAYOUT-20261127-000001',[1])
    def check(self, effects, count, error=None):
        with patch('retry.reserve',side_effect=effects) as m:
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
PY
PYTHON="$HOME/getman/venv/bin/python"
(cd "$OUT"; "$PYTHON" -B test_retry.py 2>&1 | tee retry.log; sha256sum reservation.py authorization.py attempt.py outcome.py release.py retry.py test_retry.py retry.log > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Evidence: $OUT"
echo 'Mock retry tests only; no database connections, SQL execution or provider calls'
echo 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
