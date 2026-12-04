#!/bin/bash
set -Eeuo pipefail
umask 077
PY="$HOME/getman/venv/bin/python"
[ -x "$PY" ]
OUT=$(mktemp -d "$HOME/getman-db100-final-approval.XXXXXXXX")
cd "$OUT"
cat > final_approval.py <<'PY'
import hashlib,json,re
from decimal import Decimal

class Rejected(ValueError): pass
class CommitUnknown(RuntimeError): pass

def require(ok,message):
    if not ok: raise Rejected(message)

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).digest()

def finalize(factory, actor, session, task, snapshot, request, verify_evidence):
    """Offline candidate. Trusted factory and evidence verifier required.
    All evidence/authorization writers must share the parent locking protocol.
    No automatic retry of uncertain commit. Caller supplies authenticated identity.
    """
    require(all(type(x) is int and 0<x<2**64 for x in (actor,task,snapshot)), 'identity')
    require(isinstance(request,str) and re.fullmatch(r'[!-~]{1,128}',request), 'request')
    fp=digest(['final-approval-v1',actor,task,snapshot,request])
    for attempt in range(3):
        conn=factory()
        committing=False
        try:
            conn.begin()
            with conn.cursor() as c:
                def one(sql,args):
                    c.execute(sql,args); row=c.fetchone(); require(row is not None,'missing record'); return row
                u=one('SELECT status FROM users WHERE id=%s FOR UPDATE',(actor,))
                require(u['status']=='ACTIVE','inactive actor')
                r=one('SELECT authorization_revision FROM auth_user_revisions WHERE user_id=%s FOR UPDATE',(actor,))
                s=one('SELECT authorization_revision FROM auth_sessions WHERE session_id=%s AND user_id=%s AND revoked_at IS NULL AND issued_at<=UTC_TIMESTAMP(6) AND expires_at>UTC_TIMESTAMP(6) FOR UPDATE',(session,actor))
                require(r==s,'stale authorization')
                one("SELECT ur.role_id FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=%s AND BINARY r.code='ADMIN' FOR UPDATE",(actor,))
                t=one('SELECT id,auction_id,vendor_id,task_type,status,contract_snapshot_id FROM tasks WHERE id=%s FOR UPDATE',(task,))
                require(t['status']=='AWAITING_FINAL_APPROVAL','task state')
                a=one('SELECT device_reference_id FROM auctions WHERE id=%s',(t['auction_id'],))
                slot=one('SELECT reserved_task_id,reserved_auction_id FROM device_task_slots WHERE device_reference_id=%s AND task_type=%s FOR UPDATE',(a['device_reference_id'],t['task_type']))
                require(slot['reserved_task_id']==task and slot['reserved_auction_id']==t['auction_id'],'slot identity')
                e=one('SELECT id,evidence_sha256 FROM task_evidence_snapshots WHERE task_id=%s ORDER BY revision_number DESC LIMIT 1 FOR UPDATE',(task,))
                require(e['id']==snapshot,'stale evidence')
                v=one("SELECT id FROM task_approvals WHERE task_id=%s AND snapshot_id=%s AND vendor_id=%s AND approval_stage='VENDOR' AND decision='APPROVED' FOR UPDATE",(task,snapshot,t['vendor_id']))
                f=one('SELECT * FROM auction_contract_snapshots WHERE id=%s AND vendor_id=%s FOR UPDATE',(t['contract_snapshot_id'],t['vendor_id']))
                require(verify_evidence(c,t,e,f) is True,'evidence not verified')
                c.execute("SELECT id FROM task_assignments WHERE task_id=%s AND status='ACTIVE' FOR UPDATE",(task,)); require(not c.fetchone(),'active assignment')
                amount=f['agreed_bid_amount']; require(isinstance(amount,Decimal) and amount.is_finite() and amount>=0,'amount')
                c.execute("INSERT INTO task_approvals (task_id,snapshot_id,vendor_id,approval_stage,decision,actor_user_id,vendor_approval_id,request_id,request_fingerprint,decided_at,required_vendor_stage,required_vendor_decision) VALUES (%s,%s,%s,'ADMIN','APPROVED',%s,%s,%s,%s,UTC_TIMESTAMP(6),'VENDOR','APPROVED')",(task,snapshot,t['vendor_id'],actor,v['id'],request,fp)); approval=c.lastrowid
                calc={'contract':f['id'],'amount':format(amount,'f'),'currency':f['currency'],'commission':'0.0000'}
                c.execute('INSERT INTO vendor_payables (task_id,contract_snapshot_id,vendor_id,final_approval_id,snapshot_id,currency,gross_amount,commission_amount,calculation_details,calculation_sha256,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,0,%s,%s,UTC_TIMESTAMP(6))',(task,f['id'],t['vendor_id'],approval,snapshot,f['currency'],amount,json.dumps(calc,sort_keys=True),digest(calc)))
                payable=c.lastrowid
                if t['task_type']=='GAS_FILLING':
                    c.execute("UPDATE gas_filling_contracts SET contract_status='FULFILLED',closed_at=UTC_TIMESTAMP(6) WHERE task_id=%s AND contract_status='FULFILMENT_REVIEW'",(task,))
                elif t['task_type']=='SERVICE':
                    c.execute("UPDATE service_task_details SET service_status='COMPLETED',closed_at=UTC_TIMESTAMP(6),updated_at=UTC_TIMESTAMP(6) WHERE task_id=%s AND service_status='EVIDENCE_REVIEW'",(task,))
                else: raise Rejected('task type')
                require(c.rowcount==1,'detail state')
                c.execute("UPDATE tasks SET status='COMPLETED' WHERE id=%s AND status='AWAITING_FINAL_APPROVAL'",(task,)); require(c.rowcount==1,'task update')
                c.execute('UPDATE device_task_slots SET reserved_task_id=NULL,reserved_auction_id=NULL,reserved_at=NULL WHERE device_reference_id=%s AND task_type=%s AND reserved_task_id=%s AND reserved_auction_id=%s',(a['device_reference_id'],t['task_type'],task,t['auction_id'])); require(c.rowcount==1,'release')
                c.execute("INSERT INTO task_events (task_id,actor_user_id,event_type,previous_status,new_status,event_details) VALUES (%s,%s,'FINAL_APPROVED','AWAITING_FINAL_APPROVAL','COMPLETED',%s)",(task,actor,json.dumps({'approval':approval,'payable':payable})))
            committing=True
            conn.commit()
            return approval,payable
        except BaseException as exc:
            try: conn.rollback()
            except BaseException: raise CommitUnknown('rollback unconfirmed') from exc
            if committing: raise CommitUnknown('commit unconfirmed') from exc
            if attempt<2 and getattr(exc,'args',())[:1]==(1213,): continue
            raise
        finally:
            try: conn.close()
            except Exception: pass
PY
"$PY" -I -B - <<'PY'
import ast,pathlib
p=pathlib.Path('final_approval.py'); ast.parse(p.read_text()); print('Candidate syntax: PASS')
PY
sha256sum final_approval.py > SHA256SUMS
sha256sum -c SHA256SUMS
printf '%s\n' "Candidate: $OUT" 'Database connections: NONE; SQL executed: NONE' 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
