#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[ "$(id -u)" -ne 0 ]
python3 -I - <<'PY'
from pathlib import Path
import hashlib, os, re, stat, tempfile
home=Path.home(); root=Path('/var/tmp/getman-db100-j1.alUpVJVY')
def check(p, directory=False):
    if p.resolve(strict=True)!=p: raise RuntimeError('Unexpected path: '+str(p))
    s=p.stat()
    if s.st_uid!=os.getuid() or not (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode)) or s.st_mode & 0o022: raise RuntimeError('Unsafe evidence: '+str(p))
    return p
def read(p): return check(p).read_bytes()
def digest(b): return hashlib.sha256(b).hexdigest()
expected='0125d324b723e133a33b1a514fd56df9b326713b5d5f99a7dd27860afb03c5c4'
mock=home/'getman-db100-payment-regression.LAFciqVy'
files=['runtime_identity.tsv','runtime.log','installed_triggers.txt','writer_results.tsv','contract_writer_retry_v2.py','final_approval.py','allocation.py']
suites=[(mock,'SHA256SUMS',['allocation.py','test_allocation.py','regression.log'],14),(root/'payment-allocation-test.zNnnDirx','J2AL_SHA256SUMS',files,10),(root/'payment-concurrency-test.MdUpd3sU','J2AL_SHA256SUMS',files,4),(root/'payment-failure-test.ZERyIRUG','J2AL_SHA256SUMS',files,5)]
check(root,True)
report=[]
for folder,manifest,names,count in suites:
    check(folder,True)
    raw=read(folder/manifest); entries={}
    for line in raw.decode().splitlines():
        m=re.fullmatch(r'([0-9a-f]{64})  ([a-zA-Z0-9_.-]+)',line)
        if not m or m[2] in entries: raise RuntimeError('Invalid manifest')
        entries[m[2]]=m[1]
    if set(entries)!=set(names): raise RuntimeError('Unexpected manifest inventory')
    for name in names:
        if digest(read(folder/name))!=entries[name]: raise RuntimeError('Hash mismatch: '+name)
    if entries['allocation.py']!=expected: raise RuntimeError('Candidate mismatch')
    if folder==mock:
        log=read(folder/'regression.log').decode()
        if len(re.findall(r'^test_.* \.\.\. ok$',log,re.M))!=count or not re.search(r'^Ran 14 tests in ',log,re.M) or not re.search(r'^OK$',log,re.M): raise RuntimeError('Mock results mismatch')
    else:
        rows=[x.split('\t') for x in read(folder/'writer_results.tsv').decode().splitlines()]
        if len(rows)!=count or any(len(x)!=2 or x[1]!='PASS' for x in rows) or len({x[0] for x in rows})!=count: raise RuntimeError('Integration results mismatch')
    report.append(f'{folder}\t{count}/{count}\t{len(names)}/{len(names)}\t{digest(raw)}')
    print(f'PASS: {folder.name}: {count}/{count} tests; {len(names)}/{len(names)} hashes')
source=home/'getman-db100-payment-allocation.DoCToxTc'; check(source,True)
if digest(read(source/'allocation.py'))!=expected: raise RuntimeError('Original candidate mismatch')
out=Path(tempfile.mkdtemp(prefix='getman-db100-payment-certification.',dir=home))
(out/'evidence.tsv').write_text('directory\ttests\tfiles\tmanifest_sha256\n'+'\n'.join(report)+'\n')
(out/'findings.txt').write_text('''Scope: cooperative payment allocation candidate only; 33/33 recorded test executions.
OPEN: authoritative payment verification and provider evidence.
OPEN: invoice issuance and invoice totals enforcement.
OPEN: direct-write protection and shared locking protocol across financial writers.
OPEN: accounting adjustments, bank reversals and chargebacks.
OPEN: payout provider verification, statutory deductions and actual writer deadlock recovery.
EXCLUDED: operational refund workflow by user decision; retain schema and history; enforce exclusion before activation.
OPEN: notification, background job, migration and recovery certification.
Production deployment HOLD; no GASMAN, Datalogger or MEDLYNK 2.0 changes.
''')
(out/'SHA256SUMS').write_text(''.join(f'{digest(read(out/n))}  {n}\n' for n in ['evidence.tsv','findings.txt']))
print('Payment evidence: 33/33 recorded tests; 24/24 file hashes PASS')
print('Core payment allocation evidence review: PASS; full financial certification: OPEN')
print('Evidence:',out)
print('Database connections NONE; SQL NONE; production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE')
PY
