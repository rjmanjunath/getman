#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-payout-authorization.55WpCxeK"
[[ -d "$SRC" && ! -L "$SRC" ]]
for f in reservation.py authorization.py; do
 [[ -f "$SRC/$f" && ! -L "$SRC/$f" ]]
done
printf '%s  %s\n' b15c5819e10131cb3d4b7b86ca751e19f0b31e9f8eb350cac4186003a4f32002 "$SRC/reservation.py" a37d2ee073172c172eed1f8f162b1d4ac10cffecf1b347187bdd18f21a857f3f "$SRC/authorization.py" | sha256sum -c -
OUT=$(mktemp -d "$HOME/getman-db100-payout-attempt.XXXXXXXX")
cp "$SRC/reservation.py" "$SRC/authorization.py" "$OUT/"
cat > "$OUT/attempt.py" <<'PYCODE'
from reservation import require, ident, amount, OutcomeUnknown
from decimal import Decimal
import hashlib, json, re

def prepare(factory, actor, session, payout, provider):
    # Trusted authenticated caller; dedicated dict cursor; no provider calls.
    require(ident(actor) and ident(payout), 'identity')
    require(isinstance(session,str) and 0<len(session)<=128 and session.isascii(), 'session')
    require(isinstance(provider,str) and re.fullmatch('[A-Z0-9_-]{1,64}',provider), 'provider')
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
            p=one('SELECT id,vendor_id,public_reference,currency,gross_amount,commission_amount,deduction_amount,net_amount,payout_status,created_by_user_id,approved_by_user_id,approved_at FROM vendor_payouts WHERE id=%s FOR UPDATE',(payout,))
            require(p and p['payout_status']=='APPROVED','state')
            require(p['approved_at'] is not None and ident(p['approved_by_user_id']) and p['approved_by_user_id']!=p['created_by_user_id'],'two-person approval')
            require(one("SELECT id FROM vendors WHERE id=%s AND status='APPROVED' FOR UPDATE",(p['vendor_id'],)), 'vendor')
            # Initial attempt only; definitive failure recovery requires separate verified policy.
            require(not one('SELECT id FROM vendor_payout_attempts WHERE payout_id=%s LIMIT 1 FOR UPDATE',(payout,)), 'attempt history exists')
            q.execute('SELECT payable_id,vendor_id,currency,gross_amount,commission_amount,deduction_amount,net_amount,released_at FROM vendor_payout_items WHERE payout_id=%s ORDER BY payable_id FOR UPDATE',(payout,))
            rows=q.fetchall(); require(rows,'no items'); total=Decimal(0)
            for r in rows:
                require(r['released_at'] is None and r['vendor_id']==p['vendor_id'] and r['currency']==p['currency'],'item identity')
                a=amount(r['gross_amount']); require(r['commission_amount']==r['deduction_amount']==0 and r['net_amount']==a,'item amounts')
                require(not one('SELECT payable_id FROM vendor_payout_settlements WHERE payable_id=%s FOR UPDATE',(r['payable_id'],)), 'settled')
                total+=a
            require(amount(total)==p['gross_amount']==p['net_amount'] and p['commission_amount']==p['deduction_amount']==0,'header totals')
            key=hashlib.sha256(('GETMAN-PAYOUT-V1:'+p['public_reference']+':1').encode('ascii')).hexdigest()
            q.execute("INSERT INTO vendor_payout_attempts (payout_id,attempt_number,provider_code,idempotency_key,attempt_status,created_at) VALUES (%s,1,%s,%s,'PREPARED',UTC_TIMESTAMP(6))",(payout,provider,key))
            attempt=q.lastrowid
            # Header stays APPROVED until a separately implemented submission transition.
        committing=True; c.commit(); return attempt,key
    except BaseException as exc:
        if committing: raise OutcomeUnknown('reconcile attempt before retry') from exc
        try: c.rollback()
        except BaseException as err: raise OutcomeUnknown('rollback uncertain') from err
        raise
    finally:
        try: c.close()
        except Exception: pass
PYCODE
python3 - "$OUT" <<'PYCODE'
import ast,sys,pathlib
for name in ('reservation.py','authorization.py','attempt.py'):
    ast.parse((pathlib.Path(sys.argv[1])/name).read_text())
print('Syntax: 3/3 PASS')
PYCODE
(cd "$OUT"; sha256sum reservation.py authorization.py attempt.py > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Candidate: $OUT"
echo 'Database connections: NONE; SQL executed: NONE; Provider calls: NONE'
echo 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
