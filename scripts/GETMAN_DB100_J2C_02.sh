#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
OUT=$(mktemp -d "$HOME/getman-db100-payout-reservation.XXXXXXXX")
cat > "$OUT/reservation.py" <<'PY'
from decimal import Decimal
import re, json

class OutcomeUnknown(RuntimeError): pass

def require(ok, reason):
    if not ok: raise ValueError(reason)

def ident(x):
    return type(x) is int and 0 < x < 2**64

def amount(x):
    require(isinstance(x, Decimal) and x.is_finite() and 0 < x <= Decimal('9999999999999999.9999') and x == x.quantize(Decimal('.0001')), 'invalid amount')
    return x

def reserve(factory, actor, session, vendor, currency, reference, payable_ids):
    # Trusted caller supplies authenticated session and dedicated dict-cursor connection.
    require(ident(actor) and ident(vendor), 'identity')
    require(isinstance(session,str) and 0<len(session)<=128 and session.isascii(), 'session')
    require(isinstance(currency,str) and re.fullmatch('[A-Z]{3}',currency), 'currency')
    require(isinstance(reference,str) and re.fullmatch(r'PAYOUT-[0-9]{8}-[0-9]{6}',reference), 'reference')
    require(isinstance(payable_ids,(list,tuple)) and 0<len(payable_ids)<=100 and all(map(ident,payable_ids)) and len(set(payable_ids))==len(payable_ids), 'payables')
    c=factory(); committing=False
    try:
        with c.cursor() as q:
            q.execute('SET TRANSACTION ISOLATION LEVEL READ COMMITTED')
            c.begin()
            def one(sql,args):
                q.execute(sql,args); return q.fetchone()
            require(one("SELECT id FROM users WHERE id=%s AND status='ACTIVE' FOR UPDATE",(actor,)), 'account')
            require(one('SELECT user_id FROM auth_user_revisions WHERE user_id=%s FOR UPDATE',(actor,)), 'revision')
            require(one('SELECT s.user_id FROM auth_sessions s JOIN auth_user_revisions r ON r.user_id=s.user_id AND r.authorization_revision=s.authorization_revision WHERE s.session_id=%s AND s.user_id=%s AND s.revoked_at IS NULL AND s.issued_at<=UTC_TIMESTAMP(6) AND s.expires_at>UTC_TIMESTAMP(6) FOR UPDATE',(session,actor)), 'session')
            require(one("SELECT ur.user_id FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=%s AND BINARY r.code='ADMIN' FOR UPDATE",(actor,)), 'role')
            require(one("SELECT id FROM vendors WHERE id=%s AND status='APPROVED' FOR UPDATE",(vendor,)), 'vendor')
            rows=[]
            for pid in sorted(payable_ids):
                p=one('SELECT id,vendor_id,currency,gross_amount,commission_amount,task_id,contract_snapshot_id FROM vendor_payables WHERE id=%s FOR UPDATE',(pid,))
                require(p and p['vendor_id']==vendor and p['currency']==currency and p['commission_amount']==0,'payable identity')
                require(one("SELECT t.id FROM tasks t JOIN auction_contract_snapshots f ON f.id=t.contract_snapshot_id WHERE t.id=%s AND t.status='COMPLETED' AND f.id=%s AND f.agreed_bid_amount=%s",(p['task_id'],p['contract_snapshot_id'],p['gross_amount'])), 'contract')
                require(not one('SELECT payable_id FROM vendor_payout_settlements WHERE payable_id=%s FOR UPDATE',(pid,)), 'settled')
                require(not one('SELECT id FROM vendor_payout_items WHERE active_payable_id=%s FOR UPDATE',(pid,)), 'reserved')
                rows.append((pid,amount(p['gross_amount'])))
            total=amount(sum((a for _,a in rows),Decimal(0)))
            q.execute("INSERT INTO vendor_payouts (vendor_id,public_reference,currency,gross_amount,commission_amount,deduction_amount,net_amount,payout_status,created_by_user_id,created_at) VALUES (%s,%s,%s,%s,0,0,%s,'DRAFT',%s,UTC_TIMESTAMP(6))",(vendor,reference,currency,total,total,actor))
            payout=q.lastrowid
            for pid,a in rows:
                q.execute('INSERT INTO vendor_payout_items (payout_id,payable_id,vendor_id,currency,gross_amount,commission_amount,deduction_amount,net_amount,created_at) VALUES (%s,%s,%s,%s,%s,0,0,%s,UTC_TIMESTAMP(6))',(payout,pid,vendor,currency,a,a))
            q.execute("INSERT INTO vendor_payout_events (payout_id,event_type,actor_user_id,event_details,created_at) VALUES (%s,'CREATED',%s,%s,UTC_TIMESTAMP(6))",(payout,actor,json.dumps({'payables':sorted(payable_ids),'gross':str(total)})))
        committing=True
        c.commit()
        return payout
    except BaseException as exc:
        if committing: raise OutcomeUnknown('reconcile reference before retry') from exc
        try: c.rollback()
        except BaseException as rollback: raise OutcomeUnknown('rollback uncertain') from rollback
        raise
    finally:
        try: c.close()
        except Exception: pass
PY
python3 - "$OUT/reservation.py" <<'PY'
import ast,sys
ast.parse(open(sys.argv[1]).read())
print('Candidate syntax: PASS')
PY
(cd "$OUT"; sha256sum reservation.py > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Candidate: $OUT"
echo 'Database connections: NONE; SQL executed: NONE'
echo 'Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
