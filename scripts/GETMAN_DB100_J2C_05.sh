#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-payout-attempt.jVfz24WM"
[[ -d "$SRC" && ! -L "$SRC" ]]
for f in reservation.py authorization.py attempt.py; do
 [[ -f "$SRC/$f" && ! -L "$SRC/$f" ]]
done
printf '%s  %s\n' b15c5819e10131cb3d4b7b86ca751e19f0b31e9f8eb350cac4186003a4f32002 "$SRC/reservation.py" a37d2ee073172c172eed1f8f162b1d4ac10cffecf1b347187bdd18f21a857f3f "$SRC/authorization.py" a60f145b0e3e0676346e1c02403a12717b3a82bf61ad4527841e09dafd21c4e9 "$SRC/attempt.py" | sha256sum -c -
OUT=$(mktemp -d "$HOME/getman-db100-payout-outcome.XXXXXXXX")
cp "$SRC/reservation.py" "$SRC/authorization.py" "$SRC/attempt.py" "$OUT/"
cat > "$OUT/outcome.py" <<'PY'
from reservation import require, ident, amount, OutcomeUnknown
from decimal import Decimal
import json

def transition(factory, actor, session, payout, attempt, action, verify=None):
    # Trusted caller and read-only, server-owned evidence verifier required.
    require(all(map(ident,(actor,payout,attempt))), 'identity')
    require(isinstance(session,str) and 0<len(session)<=128 and session.isascii(),'session')
    require(action in ('SUBMITTED','OUTCOME_UNKNOWN','SUCCEEDED','FAILED'),'action')
    c=factory(); committing=False
    try:
        with c.cursor() as q:
            q.execute('SET TRANSACTION ISOLATION LEVEL READ COMMITTED'); c.begin()
            def one(sql,args):
                q.execute(sql,args); return q.fetchone()
            require(one("SELECT id FROM users WHERE id=%s AND status='ACTIVE' FOR UPDATE",(actor,)), 'account')
            require(one('SELECT user_id FROM auth_user_revisions WHERE user_id=%s FOR UPDATE',(actor,)), 'revision')
            require(one('SELECT s.user_id FROM auth_sessions s JOIN auth_user_revisions r ON r.user_id=s.user_id AND r.authorization_revision=s.authorization_revision WHERE s.session_id=%s AND s.user_id=%s AND s.revoked_at IS NULL AND s.issued_at<=UTC_TIMESTAMP(6) AND s.expires_at>UTC_TIMESTAMP(6) FOR UPDATE',(session,actor)), 'session')
            require(one("SELECT ur.user_id FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=%s AND BINARY r.code='ADMIN' FOR UPDATE",(actor,)), 'role')
            p=one('SELECT id,vendor_id,currency,gross_amount,net_amount,commission_amount,deduction_amount,payout_status,created_by_user_id,approved_by_user_id,approved_at FROM vendor_payouts WHERE id=%s FOR UPDATE',(payout,))
            require(p and p['approved_at'] is not None and ident(p['approved_by_user_id']) and p['approved_by_user_id']!=p['created_by_user_id'],'approval')
            a=one('SELECT id,provider_code,idempotency_key,external_reference,attempt_status FROM vendor_payout_attempts WHERE id=%s AND payout_id=%s FOR UPDATE',(attempt,payout))
            require(a,'attempt')
            allowed={'SUBMITTED':{('APPROVED','PREPARED')},'OUTCOME_UNKNOWN':{('PROCESSING','SUBMITTED')},'SUCCEEDED':{('PROCESSING','SUBMITTED'),('OUTCOME_UNKNOWN','OUTCOME_UNKNOWN')},'FAILED':{('PROCESSING','SUBMITTED'),('OUTCOME_UNKNOWN','OUTCOME_UNKNOWN')}}
            require((p['payout_status'],a['attempt_status']) in allowed[action],'state')
            q.execute('SELECT id,payable_id,vendor_id,currency,gross_amount,net_amount,commission_amount,deduction_amount,released_at FROM vendor_payout_items WHERE payout_id=%s ORDER BY payable_id FOR UPDATE',(payout,))
            rows=q.fetchall(); require(rows,'items'); total=Decimal(0)
            for r in rows:
                require(r['released_at'] is None and r['vendor_id']==p['vendor_id'] and r['currency']==p['currency'],'item identity')
                v=amount(r['gross_amount']); require(r['net_amount']==v and r['commission_amount']==r['deduction_amount']==0,'item amount'); total+=v
                require(not one('SELECT payable_id FROM vendor_payout_settlements WHERE payable_id=%s FOR UPDATE',(r['payable_id'],)),'settled')
            require(amount(total)==p['gross_amount']==p['net_amount'] and p['commission_amount']==p['deduction_amount']==0,'totals')
            digest=None; ref=a['external_reference']
            if action in ('SUCCEEDED','FAILED'):
                require(callable(verify),'verified outcome required')
                evidence=verify(dict(p),dict(a),action)
                require(isinstance(evidence,tuple) and len(evidence)==2,'evidence')
                newref,digest=evidence
                require(isinstance(newref,str) and 0<len(newref)<=191 and newref.isascii() and (ref is None or ref==newref),'reference')
                require(type(digest) is bytes and len(digest)==32,'digest'); ref=newref
            terminal=action in ('SUCCEEDED','FAILED')
            q.execute('UPDATE vendor_payout_attempts SET attempt_status=%s,external_reference=%s,finished_at='+('UTC_TIMESTAMP(6)' if terminal else 'NULL')+' WHERE id=%s AND payout_id=%s',(action,ref,attempt,payout)); require(q.rowcount==1,'attempt update')
            if action=='SUCCEEDED':
                for r in rows:
                    q.execute('INSERT INTO vendor_payout_settlements (payable_id,payout_id,payout_item_id,payout_attempt_id,vendor_id,currency,gross_amount,commission_amount,deduction_amount,net_amount,reconciliation_sha256,settled_at) VALUES (%s,%s,%s,%s,%s,%s,%s,0,0,%s,%s,UTC_TIMESTAMP(6))',(r['payable_id'],payout,r['id'],attempt,p['vendor_id'],p['currency'],r['gross_amount'],r['net_amount'],digest))
            status={'SUBMITTED':'PROCESSING','OUTCOME_UNKNOWN':'OUTCOME_UNKNOWN','SUCCEEDED':'PAID','FAILED':'FAILED'}[action]
            q.execute('UPDATE vendor_payouts SET payout_status=%s,paid_at='+('UTC_TIMESTAMP(6)' if action=='SUCCEEDED' else 'NULL')+' WHERE id=%s',(status,payout)); require(q.rowcount==1,'header update')
            event='PAID' if action=='SUCCEEDED' else action
            q.execute('INSERT INTO vendor_payout_events (payout_id,event_type,actor_user_id,event_details,created_at) VALUES (%s,%s,%s,%s,UTC_TIMESTAMP(6))',(payout,event,actor,json.dumps({'attempt':attempt,'evidence_sha256':digest.hex() if digest else None})))
        committing=True; c.commit(); return status
    except BaseException as exc:
        if committing: raise OutcomeUnknown('reconcile before retry') from exc
        try: c.rollback()
        except BaseException as err: raise OutcomeUnknown('rollback uncertain') from err
        raise
    finally:
        try: c.close()
        except Exception: pass
PY
python3 -I - "$OUT" <<'PY'
import ast,sys,pathlib
for n in ('reservation.py','authorization.py','attempt.py','outcome.py'):
    ast.parse((pathlib.Path(sys.argv[1])/n).read_text())
print('Syntax: 4/4 PASS')
PY
(cd "$OUT"; sha256sum reservation.py authorization.py attempt.py outcome.py > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Candidate: $OUT"
echo 'Database connections: NONE; SQL executed: NONE; Provider calls: NONE'
echo 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
