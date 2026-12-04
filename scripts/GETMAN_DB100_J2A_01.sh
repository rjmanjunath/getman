#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 - <<'PY'
import hashlib, os
from pathlib import Path
if os.getuid()==0: raise SystemExit('HOLD: Do not run as root')
h=Path.home()
a=Path('/var/tmp/getman-db100-j1.alUpVJVY/schema-audit.TqHG3M7N')
def read(p):
    if any(x.is_symlink() for x in (p,*p.parents)) or not p.is_file() or p.stat().st_uid!=os.getuid():
        raise SystemExit('HOLD: Unsafe source '+str(p))
    return p.read_bytes()
for p,d in [(h/'getman-db100-i-corrections01/transaction_enforcement_register.txt','c9bb53b115dd4e035c29c1096299d3da1419b3d9cc9e853e041525a90fa02583'),(h/'getman-db100-certification01/isolated_test_matrix.txt','195b080428dbc43d5c0bb171fa1ef6cb02f5b9056a9e9527fa3d66c02c621030')]:
    b=read(p)
    if hashlib.sha256(b).hexdigest()!=d: raise SystemExit('HOLD: Source digest mismatch')
    print('\n=== '+p.name+' ===',flush=True)
    print(b.decode())
print('\n=== AUDIT METADATA FORMAT ===')
for name in ('tables.tsv','constraints.tsv','checks.tsv','foreign_keys.tsv','referential_actions.tsv','indexes.tsv','columns.tsv','show_create_tables.txt'):
    b=read(a/name)
    print(name, 'SHA256',hashlib.sha256(b).hexdigest(),'lines',len(b.splitlines()))
    if name!='show_create_tables.txt':
        print('\n'.join(b.decode().splitlines()[:2]))
print('\nGETMAN J2A-01 source review: PASS')
print('Database connections: NONE; SQL executed: NONE; Files modified: NONE')
print('MEDLYNK 2.0: OUTSIDE SCOPE; Production deployment: HOLD')
PY
