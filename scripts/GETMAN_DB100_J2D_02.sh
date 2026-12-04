#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[ "$(id -u)" -ne 0 ] || exit 1
OUT=$(mktemp -d "$HOME/getman-db100-payment-allocation.XXXXXXXX")
cat > "$OUT/allocation.py" <<'PY'
from decimal import Decimal
import hashlib,json
class OutcomeUnknown(RuntimeError): pass
def require(ok,msg):
    if not ok: raise ValueError(msg)
def allocate(factory,actor,session,payment,invoice,amount,request):
    # Dedicated fresh dict-cursor connection; authenticated server caller only.
    require(all(type(x) is int and 0<x<2**64 for x in (actor,payment,invoice)), 'identity')
    require(all(isinstance(x,str) and 0<len(x)<=128 and x.isascii() and x.isprintable() for x in (session,request)), 'token')
    require(isinstance(amount,Decimal) and amount.is_finite() and 0<amount<=Decimal('9999999999999999.9999') and amount==amount.quantize(Decimal('.0001')), 'amount')
    amount=amount.quantize(Decimal('.0001'))
    digest=hashlib.sha256(json.dumps(['allocation-v1',actor,payment,invoice,str(amount)],separators=(',',':')).encode()).digest()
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
            old=one('SELECT id,request_fingerprint FROM payment_allocations WHERE allocated_by_user_id=%s AND request_id=%s FOR UPDATE',(actor,request))
            if old:
                require(old['request_fingerprint']==digest,'changed request'); c.rollback(); return old['id']
            p=one('SELECT * FROM payments WHERE id=%s FOR UPDATE',(payment,))
            require(p and p['payment_status']=='VERIFIED' and p['verified_at'] is not None,'payment')
            i=one('SELECT * FROM invoices WHERE id=%s FOR UPDATE',(invoice,))
            require(i and i['invoice_status']=='ISSUED' and i['customer_id']==p['customer_id'] and i['currency']==p['currency'],'invoice identity')
            # Fail closed on historical refunds/reversals or adjustments until separate accounting policy is verified.
            require(not one('SELECT id FROM payment_refunds WHERE payment_id=%s LIMIT 1',(payment,)), 'historical refund requires review')
            require(not one('SELECT id FROM payment_allocation_reversals WHERE payment_id=%s OR invoice_id=%s LIMIT 1',(payment,invoice)), 'historical reversal requires review')
            require(not one('SELECT id FROM invoice_adjustments WHERE invoice_id=%s LIMIT 1',(invoice,)), 'adjusted invoice requires review')
            used=one('SELECT COALESCE(SUM(amount),0) AS total FROM payment_allocations WHERE payment_id=%s',(payment,))['total']
            paid=one('SELECT COALESCE(SUM(amount),0) AS total FROM payment_allocations WHERE invoice_id=%s',(invoice,))['total']
            require(used+amount<=p['amount'],'payment balance')
            require(paid+amount<=i['grand_total'],'invoice balance')
            q.execute('INSERT INTO payment_allocations (payment_id,invoice_id,currency,amount,allocated_by_user_id,request_id,request_fingerprint,allocated_at,customer_id) VALUES (%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6),%s)',(payment,invoice,p['currency'],amount,actor,request,digest,p['customer_id']))
            result=q.lastrowid
            q.execute("INSERT INTO payment_events (payment_id,event_type,actor_user_id,event_details,created_at) VALUES (%s,'ALLOCATED',%s,%s,UTC_TIMESTAMP(6))",(payment,actor,json.dumps({'allocation_id':result,'invoice_id':invoice,'amount':str(amount),'request_id':request})))
        committing=True; c.commit(); return result
    except BaseException as exc:
        if committing: raise OutcomeUnknown('reconcile request before retry') from exc
        try: c.rollback()
        except BaseException as err: raise OutcomeUnknown('rollback uncertain') from err
        raise
    finally:
        try: c.close()
        except Exception: pass
PY
python3 - "$OUT/allocation.py" <<'PY'
import ast,sys
ast.parse(open(sys.argv[1]).read()); print('Candidate syntax: PASS')
PY
(cd "$OUT"; sha256sum allocation.py > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "Candidate: $OUT"
echo 'Database connections: NONE; SQL executed: NONE; Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE'
