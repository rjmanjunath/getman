#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-payout-reservation.CEqLjA91"
[[ ! -L "$SRC" && -d "$SRC" && ! -L "$SRC/reservation.py" && -f "$SRC/reservation.py" ]]
printf '%s  %s\n' b15c5819e10131cb3d4b7b86ca751e19f0b31e9f8eb350cac4186003a4f32002 "$SRC/reservation.py" | sha256sum -c -
OUT=$(mktemp -d "$HOME/getman-db100-payout-authorization.XXXXXXXX")
cp "$SRC/reservation.py" "$OUT/"
cat > "$OUT/authorization.py" <<'PYCODE'
from reservation import require, ident, amount, OutcomeUnknown
from decimal import Decimal
import json

def approve(factory, actor, session, payout):
    require(ident(actor) and ident(payout), 'identity')
    require(isinstance(session,str) and 0<len(session)<=128 and session.isascii(), 'session')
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
            p=one('SELECT id,vendor_id,currency,gross_amount,commission_amount,deduction_amount,net_amount,payout_status,created_by_user_id FROM vendor_payouts WHERE id=%s FOR UPDATE',(payout,))
            require(p and p['payout_status']=='DRAFT','state')
            require(p['created_by_user_id']!=actor,'separate approver')
            require(one("SELECT id FROM vendors WHERE id=%s AND status='APPROVED' FOR UPDATE",(p['vendor_id'],)), 'vendor')
            require(not one('SELECT id FROM vendor_payout_attempts WHERE payout_id=%s LIMIT 1 FOR UPDATE',(payout,)), 'attempt exists')
            q.execute('SELECT payable_id,vendor_id,currency,gross_amount,commission_amount,deduction_amount,net_amount,released_at FROM vendor_payout_items WHERE payout_id=%s ORDER BY payable_id FOR UPDATE',(payout,))
            rows=q.fetchall(); require(rows,'no items')
            total=Decimal(0)
            for r in rows:
                require(r['released_at'] is None and r['vendor_id']==p['vendor_id'] and r['currency']==p['currency'],'item identity')
                a=amount(r['gross_amount']); require(r['commission_amount']==r['deduction_amount']==0 and r['net_amount']==a,'item amounts')
                require(not one('SELECT payable_id FROM vendor_payout_settlements WHERE payable_id=%s FOR UPDATE',(r['payable_id'],)), 'settled')
                total+=a
            require(amount(total)==p['gross_amount']==p['net_amount'] and p['commission_amount']==p['deduction_amount']==0,'header totals')
            q.execute("UPDATE vendor_payouts SET payout_status='APPROVED',approved_by_user_id=%s,approved_at=UTC_TIMESTAMP(6) WHERE id=%s AND payout_status='DRAFT'",(actor,payout)); require(q.rowcount==1,'update')
            q.execute("INSERT INTO vendor_payout_events (payout_id,event_type,actor_user_id,event_details,created_at) VALUES (%s,'APPROVED',%s,%s,UTC_TIMESTAMP(6))",(payout,actor,json.dumps({'gross':str(total)})))
        committing=True; c.commit(); return payout
    except BaseException as exc:
        if committing: raise OutcomeUnknown('reconcile approval before retry') from exc
        try: c.rollback()
        except BaseException as err: raise OutcomeUnknown('rollback uncertain') from err
        raise
    finally:
        try: c.close()
        except Exception: pass
PYCODE
python3 - "$OUT" <<'PYCODE'
import ast,sys,pathlib
for p in pathlib.Path(sys.argv[1]).glob('*.py'): ast.parse(p.read_text())
print('Syntax: 2/2 PASS')
PYCODE
(cd "$OUT"; sha256sum reservation.py authorization.py > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Candidate: $OUT"
echo 'Database connections: NONE; SQL executed: NONE'
echo 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
