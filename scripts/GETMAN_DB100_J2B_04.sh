#!/bin/bash
set -Eeuo pipefail
umask 077
PY="$HOME/getman/venv/bin/python"
SRC="$HOME/getman-db100-final-approval.iCT0tTdB/final_approval.py"
[ -f "$SRC" ] && [ ! -L "$SRC" ]
[ "$(realpath "$SRC")" = "$SRC" ]
EXPECTED='af2c6ab85fbf816e46ff5014c3a01d00be2957ff5b53db0cf93068680f047c09'
printf '%s  %s\n' "$EXPECTED" "$SRC" | sha256sum -c -
OUT=$(mktemp -d "$HOME/getman-db100-evidence.XXXXXXXX")
cd "$OUT"
cp "$SRC" final_approval.py
cat > evidence.py <<'PY'
"""Offline verifier candidate. Requires shared parent-task lock protocol.
Digest format v1 is proposed, not a migration of existing evidence hashes.
External storage and service scope checks must be trusted server adapters.
"""
import hashlib,json
from decimal import Decimal
from datetime import datetime
from final_approval import require

def canonical(x):
    if isinstance(x,Decimal): return format(x,'f')
    if isinstance(x,bytes): return x.hex()
    if isinstance(x,datetime): return x.isoformat(timespec='microseconds')
    raise TypeError(type(x).__name__)

def fingerprint(manifest):
    return hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(',',':'),default=canonical).encode()).digest()

def verify(c,t,e,f,storage_check,scope_check):
    task=t['id']; snapshot=e['id']
    def rows(sql,args):
        c.execute(sql,args); return list(c.fetchall())
    def photos(table,p):
        result=rows('SELECT * FROM '+table+' WHERE proof_id=%s ORDER BY photo_number FOR UPDATE',(p['id'],))
        require(bool(result),'missing photo')
        for x in result:
            require(x['file_size_bytes']>0 and x['verified_at']>=x['stored_at'] and storage_check(x) is True,'unverified photo')
        return result
    assignments=rows('SELECT * FROM task_assignments WHERE task_id=%s ORDER BY id FOR UPDATE',(task,))
    require(not any(a['status']=='ACTIVE' for a in assignments),'active assignment')
    completed={a['id']:a for a in assignments if a['status']=='COMPLETED'}
    require(bool(completed),'no completed assignment')
    manifest={'version':'getman-evidence-v1','task':task,'snapshot':snapshot,'contract':f['id'],'items':[]}
    ids=[]
    if t['task_type']=='GAS_FILLING':
        sessions=rows('SELECT * FROM gas_filling_sessions WHERE task_id=%s ORDER BY session_number FOR UPDATE',(task,))
        require(all(s['session_status'] in ('PROOF_SUBMITTED','CANCELLED') for s in sessions),'unfinished session')
        done=[s for s in sessions if s['session_status']=='PROOF_SUBMITTED']
        require(bool(done) and {s['assignment_id'] for s in done}==set(completed),'session coverage')
        quantity=Decimal(0); last=None
        for s in done:
            require(completed[s['assignment_id']]['worker_id']==s['driver_worker_id'],'driver mismatch')
            for stage in ('BEFORE','AFTER'):
                proofs=rows('SELECT * FROM gas_filling_proofs WHERE session_id=%s AND proof_stage=%s ORDER BY revision_number DESC FOR UPDATE',(s['id'],stage))
                require(bool(proofs),'missing proof'); p=proofs[0]
                require(p['task_id']==task and p['driver_worker_id']==s['driver_worker_id'],'proof identity')
                ids.append(p['id']); manifest['items'].append({'proof':p,'photos':photos('gas_filling_photos',p)})
                if stage=='AFTER':
                    last=p['gas_percentage']
                    if f['completion_basis']=='CONTRACTED_QUANTITY':
                        require(p['delivered_quantity_kg'] is not None and bool(p['quantity_source_ref']),'missing quantity')
                        quantity+=p['delivered_quantity_kg']
        if f['completion_basis']=='TARGET_PERCENTAGE': require(last>=f['target_percentage'],'target not achieved')
        elif f['completion_basis']=='CONTRACTED_QUANTITY': require(quantity>=f['contracted_quantity_kg'],'quantity not achieved')
        else: require(False,'basis')
        table='task_evidence_snapshot_proofs'; other='task_evidence_snapshot_service_proofs'
    elif t['task_type']=='SERVICE':
        require(f['completion_basis']=='SERVICE_SCOPE','basis')
        for aid,a in sorted(completed.items()):
            proofs=rows('SELECT * FROM service_task_proofs WHERE assignment_id=%s ORDER BY revision_number DESC FOR UPDATE',(aid,))
            require(bool(proofs),'missing service proof'); p=proofs[0]
            require(p['task_id']==task and p['technician_worker_id']==a['worker_id'],'technician mismatch')
            images=photos('service_task_photos',p)
            require({'BEFORE','AFTER'}<={x['evidence_category'] for x in images},'service photos incomplete')
            ids.append(p['id']); manifest['items'].append({'proof':p,'photos':images})
        require(scope_check(f,manifest) is True,'service scope unverified')
        table='task_evidence_snapshot_service_proofs'; other='task_evidence_snapshot_proofs'
    else: require(False,'task type')
    mapped=rows('SELECT proof_id FROM '+table+' WHERE snapshot_id=%s AND task_id=%s FOR UPDATE',(snapshot,task))
    require(sorted(ids)==sorted(x['proof_id'] for x in mapped),'snapshot proof mismatch')
    require(not rows('SELECT proof_id FROM '+other+' WHERE snapshot_id=%s FOR UPDATE',(snapshot,)),'mixed evidence')
    require(fingerprint(manifest)==e['evidence_sha256'],'evidence digest mismatch')
    return True

def adapter(storage_check,scope_check):
    return lambda c,t,e,f: verify(c,t,e,f,storage_check,scope_check)
PY
"$PY" -I -B - <<'PY'
import ast,pathlib,sys
for name in ('final_approval.py','evidence.py'): ast.parse(pathlib.Path(name).read_text())
sys.path.insert(0,str(pathlib.Path.cwd()))
from evidence import fingerprint
from decimal import Decimal
assert fingerprint({'a':Decimal('1.0000')})==fingerprint({'a':Decimal('1.0000')})
assert fingerprint({'a':1})!=fingerprint({'a':2})
print('Syntax: 2/2 PASS; digest smoke checks: 2/2 PASS')
PY
sha256sum final_approval.py evidence.py > SHA256SUMS
sha256sum -c SHA256SUMS
printf '%s\n' "Candidate: $OUT" 'Database connections: NONE; SQL executed: NONE' 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
