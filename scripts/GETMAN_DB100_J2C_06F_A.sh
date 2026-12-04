#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-payout-retry.e792qBLH"
OUT=$(mktemp -d "$HOME/getman-db100-payout-reconcile.XXXXXXXX")
python3 - "$SRC" "$OUT" <<'PY'
import pathlib,sys,hashlib,shutil
src,out=map(pathlib.Path,sys.argv[1:]); home=pathlib.Path.home().resolve()
assert src.resolve()==src and src.parent==home and src.is_dir()
hashes={'reservation.py':'b15c5819e10131cb3d4b7b86ca751e19f0b31e9f8eb350cac4186003a4f32002','authorization.py':'a37d2ee073172c172eed1f8f162b1d4ac10cffecf1b347187bdd18f21a857f3f','attempt.py':'a60f145b0e3e0676346e1c02403a12717b3a82bf61ad4527841e09dafd21c4e9','outcome.py':'8902b46add9b5351858435627368c8194536f607831aebc6c578681c9605dba7','release.py':'b5bcdd19e0a65fadbd525a98294346d72d7053edfa009fe547ad63a4105e8315'}
hashes['retry.py']='4873495aa8b12e7c12fbfef404037766554ab6e0af21793d8b9f2ed71fe284dd'
for name,digest in hashes.items():
 p=src/name
 assert p.is_file() and not p.is_symlink() and p.resolve()==p
 assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,name
 shutil.copyfile(p,out/name); print(name+': OK')
PY
cat > "$OUT/reconciliation.py" <<'PY'
from reservation import require, ident
import re, json
from decimal import Decimal

def reconcile(factory, actor, session, vendor, currency, reference, payable_ids):
    # Dedicated trusted connection; no provider calls or financial writes.
    require(ident(actor) and ident(vendor), 'identity')
    require(isinstance(session,str) and 0<len(session)<=128 and session.isascii(), 'session')
    require(isinstance(currency,str) and re.fullmatch('[A-Z]{3}',currency), 'currency')
    require(isinstance(reference,str) and re.fullmatch(r'PAYOUT-[0-9]{8}-[0-9]{6}',reference), 'reference')
    require(isinstance(payable_ids,(list,tuple)) and 0<len(payable_ids)<=100 and all(map(ident,payable_ids)) and len(set(payable_ids))==len(payable_ids), 'payables')
    c=factory()
    try:
        with c.cursor() as q:
            q.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            q.execute('START TRANSACTION READ ONLY, WITH CONSISTENT SNAPSHOT')
            def one(sql,args):
                q.execute(sql,args); return q.fetchone()
            require(one("SELECT u.id FROM users u JOIN auth_sessions s ON s.user_id=u.id JOIN auth_user_revisions r ON r.user_id=u.id AND r.authorization_revision=s.authorization_revision JOIN user_roles ur ON ur.user_id=u.id JOIN roles ro ON ro.id=ur.role_id WHERE u.id=%s AND u.status='ACTIVE' AND s.session_id=%s AND s.revoked_at IS NULL AND s.issued_at<=UTC_TIMESTAMP(6) AND s.expires_at>UTC_TIMESTAMP(6) AND BINARY ro.code='ADMIN'",(actor,session)), 'authority')
            p=one('SELECT id,vendor_id,currency,created_by_user_id,payout_status,gross_amount FROM vendor_payouts WHERE public_reference=%s',(reference,))
            if p is None: return {'outcome':'UNRESOLVED'}
            require((p['created_by_user_id'],p['vendor_id'],p['currency'])==(actor,vendor,currency),'request mismatch')
            q.execute('SELECT payable_id,gross_amount FROM vendor_payout_items WHERE payout_id=%s ORDER BY payable_id',(p['id'],))
            items=q.fetchall()
            require([i['payable_id'] for i in items]==sorted(payable_ids) and sum(i['gross_amount'] for i in items)==p['gross_amount'],'request mismatch')
            q.execute("SELECT actor_user_id,event_details FROM vendor_payout_events WHERE payout_id=%s AND event_type='CREATED'",(p['id'],))
            events=q.fetchall()
            require(len(events)==1 and events[0]['actor_user_id']==actor,'creation evidence')
            details=events[0]['event_details']
            if isinstance(details,str): details=json.loads(details)
            require(details['payables']==sorted(payable_ids) and Decimal(details['gross'])==p['gross_amount'],'creation evidence')
            return {'outcome':'COMMITTED','payout_id':p['id'],'status':p['payout_status']}
    finally:
        try: c.rollback()
        finally: c.close()
PY
python3 - "$OUT/reconciliation.py" <<'PY'
import ast,sys
ast.parse(open(sys.argv[1]).read())
print('Reconciliation syntax: PASS')
PY
(cd "$OUT"; sha256sum reservation.py authorization.py attempt.py outcome.py release.py retry.py reconciliation.py > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Candidate: $OUT"
echo 'No database connections, SQL execution or provider calls during preparation'
echo 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
