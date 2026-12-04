#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
SRC="$HOME/getman-db100-payout-outcome.rYv44VHf"
[[ -d "$SRC" && ! -L "$SRC" ]]
for f in reservation.py authorization.py attempt.py outcome.py; do
 [[ -f "$SRC/$f" && ! -L "$SRC/$f" ]]
done
printf '%s  %s\n' b15c5819e10131cb3d4b7b86ca751e19f0b31e9f8eb350cac4186003a4f32002 "$SRC/reservation.py" a37d2ee073172c172eed1f8f162b1d4ac10cffecf1b347187bdd18f21a857f3f "$SRC/authorization.py" a60f145b0e3e0676346e1c02403a12717b3a82bf61ad4527841e09dafd21c4e9 "$SRC/attempt.py" 8902b46add9b5351858435627368c8194536f607831aebc6c578681c9605dba7 "$SRC/outcome.py" | sha256sum -c -
OUT=$(mktemp -d "$HOME/getman-db100-payout-release.XXXXXXXX")
for f in reservation.py authorization.py attempt.py outcome.py; do cp "$SRC/$f" "$OUT/$f"; done
cat > "$OUT/release.py" <<'PY'
from reservation import require, ident, OutcomeUnknown
import json

def release(factory, actor, session, payout, reason):
    require(all(map(ident,(actor,payout))), 'identity')
    require(isinstance(session,str) and 0<len(session)<=128 and session.isascii(),'session')
    require(isinstance(reason,str) and 0<len(reason.strip())<=1000 and len(reason)<=1000,'reason')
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
            p=one('SELECT payout_status FROM vendor_payouts WHERE id=%s FOR UPDATE',(payout,))
            require(p and p['payout_status'] in ('DRAFT','APPROVED','FAILED'),'state')
            q.execute('SELECT id,attempt_status FROM vendor_payout_attempts WHERE payout_id=%s ORDER BY id FOR UPDATE',(payout,))
            attempts=q.fetchall()
            require((p['payout_status'] in ('DRAFT','APPROVED') and not attempts) or (p['payout_status']=='FAILED' and attempts and all(a['attempt_status']=='FAILED' for a in attempts)),'attempt protection')
            q.execute('SELECT id,payable_id,released_at FROM vendor_payout_items WHERE payout_id=%s ORDER BY payable_id FOR UPDATE',(payout,))
            rows=q.fetchall(); require(rows,'items')
            for r in rows:
                require(r['released_at'] is None,'already released')
                require(one('SELECT id FROM vendor_payables WHERE id=%s FOR UPDATE',(r['payable_id'],)),'payable')
                require(not one('SELECT payable_id FROM vendor_payout_settlements WHERE payable_id=%s FOR UPDATE',(r['payable_id'],)),'settled')
            for r in rows:
                q.execute('UPDATE vendor_payout_items SET released_at=UTC_TIMESTAMP(6),release_reason=%s,released_by_user_id=%s WHERE id=%s AND released_at IS NULL',(reason,actor,r['id']))
                require(q.rowcount==1,'release')
            q.execute("UPDATE vendor_payouts SET payout_status='CANCELLED' WHERE id=%s",(payout,)); require(q.rowcount==1,'header')
            q.execute("INSERT INTO vendor_payout_events (payout_id,event_type,actor_user_id,event_details,created_at) VALUES (%s,'CANCELLED',%s,%s,UTC_TIMESTAMP(6))",(payout,actor,json.dumps({'reason':reason,'previous_status':p['payout_status'],'released_items':[r['id'] for r in rows]})))
        committing=True; c.commit(); return 'CANCELLED'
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
for n in ('reservation.py','authorization.py','attempt.py','outcome.py','release.py'):
    ast.parse((pathlib.Path(sys.argv[1])/n).read_text())
print('Syntax: 5/5 PASS')
PY
(cd "$OUT"; sha256sum reservation.py authorization.py attempt.py outcome.py release.py > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Candidate: $OUT"
echo 'Database connections: NONE; SQL executed: NONE; Provider calls: NONE'
echo 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
