#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 - <<'PY'
import hashlib, os, re
from pathlib import Path
if os.getuid()==0: raise SystemExit('HOLD: Do not run as root')
h=Path.home()
a=Path('/var/tmp/getman-db100-j1.alUpVJVY/schema-audit.TqHG3M7N')
def read(p,d):
    if any(x.is_symlink() for x in (p,*p.parents)) or not p.is_file() or p.stat().st_uid!=os.getuid():
        raise SystemExit('HOLD: Unsafe source '+str(p))
    b=p.read_bytes()
    if hashlib.sha256(b).hexdigest()!=d: raise SystemExit('HOLD: Digest mismatch '+p.name)
    return b.decode()
sql=read(h/'getman-db100-execution01/execution_candidate.sql','5cde892ba0c29840a0d80fd0e448bcf324d79403544134ebf967a94be4fee132')
meta=read(a/'show_create_tables.txt','2b89378a49864e85e7e0b1eff9628ae83f9bb8e88a8251ae54d826b024cdd513')
cols=read(a/'columns.tsv','6d69c7f713ded9d202560a397da65e5fad93ec3b555b180e790b8edc5758cf35')
tables={'auction_bids', 'vendor_workers', 'service_task_photos', 'auctions', 'auth_user_revisions', 'service_task_proofs', 'permissions', 'gas_filling_photos', 'device_references', 'task_evidence_snapshot_service_proofs', 'auth_sessions', 'task_assignments', 'workers', 'subadmin_permissions', 'auction_awards'}
print('=== VERIFIED FINAL APPROVAL SUPPORTING DEPENDENCY DDL ===')
seen=set()
for s in sql.split(';'):
    s=s.strip()
    m=re.match(r'^(CREATE|ALTER)\s+TABLE\s+`?([a-zA-Z_][a-zA-Z0-9_]*)`?\s',s,re.I)
    if m and m[2] in tables:
        print(s+';\n')
        if m[1].upper()=='CREATE': seen.add(m[2])
if seen!=tables: raise SystemExit('HOLD: Missing table definitions '+str(tables-seen))
print('=== ACTUAL COLUMN METADATA ===')
for line in cols.splitlines():
    if line.split('\t',1)[0] in tables: print(line)
print('=== FINAL APPROVAL SUPPORTING DEPENDENCY REVIEW COMPLETE ===')
print('Source integrity: 3/3 PASS; Table coverage: 15/15 PASS')
print('Database connections: NONE; SQL executed: NONE; Files modified: NONE')
print('MEDLYNK 2.0: OUTSIDE SCOPE; Production deployment: HOLD')
PY
