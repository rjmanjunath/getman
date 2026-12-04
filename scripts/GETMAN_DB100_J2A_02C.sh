#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 - <<'PY'
import hashlib, os
from pathlib import Path
p=Path.home()/ 'getman-db100-contract-validation.rvhzyjfm/contract_validation.v1.candidate.py'
if any(x.is_symlink() for x in (p,*p.parents)) or not p.is_file() or p.stat().st_uid != os.getuid():
    raise SystemExit('HOLD: unsafe candidate')
b=p.read_bytes()
if hashlib.sha256(b).hexdigest()!='62a0eceac3a8d543c96ee988ebbc535f71cabacd8ded79c30994403cccaa46e5':
    raise SystemExit('HOLD: candidate digest mismatch')
print('V1 candidate integrity: PASS')
print('=== EXACT VALIDATOR INTERFACE ===')
print(b.decode())
print('=== END SOURCE ===')
print('Database connections: NONE; Files modified: NONE')
print('MEDLYNK 2.0: OUTSIDE SCOPE; Production deployment: HOLD')
PY
