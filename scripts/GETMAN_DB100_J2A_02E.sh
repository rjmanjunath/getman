#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 -I -B - <<'PY'
from pathlib import Path
import hashlib, os, stat
home=Path.home()
root=home/'getman-db100-contract-repository.iveb2hua'
assert root.resolve()==root and root.is_dir() and root.stat().st_uid==os.getuid()
for name, digest in [('contract_repository.py','9e792b2b204c8b6e58800b44d5fd7f340247ba4eac8a422bf2df303bcd5815ec'),('test_contract_repository.py','0d9fc06f45ba89f7b28a13f52c5958e817b11b1f375039221b1d19c19887759b')]:
    p=root/name
    assert p.resolve()==p and stat.S_ISREG(p.lstat().st_mode) and p.stat().st_uid==os.getuid()
    data=p.read_bytes()
    assert hashlib.sha256(data).hexdigest()==digest, name
    compile(data,str(p),'exec')
    print('PASS:',name)
    print('=== EXACT SOURCE:',name,'===')
    print(data.decode('utf-8'))
print('Repository source integrity: 2/2 PASS')
print('Database connections: NONE; SQL executed: NONE; Existing files modified: NONE')
print('MEDLYNK 2.0: OUTSIDE SCOPE; Production deployment: HOLD')
PY
