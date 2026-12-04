from .reservation import require, ident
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
