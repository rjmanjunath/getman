from .reservation import require, ident, OutcomeUnknown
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
