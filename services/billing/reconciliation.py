from .final_approval import digest, require, Rejected

def reconcile(factory, actor, session, task, snapshot, request):
    conn=factory()
    try:
        conn.begin()
        with conn.cursor() as c:
            def one(sql,args):
                c.execute(sql,args); return c.fetchone()
            u=one('SELECT status FROM users WHERE id=%s FOR UPDATE',(actor,))
            require(u and u['status']=='ACTIVE','actor')
            r=one('SELECT authorization_revision FROM auth_user_revisions WHERE user_id=%s FOR UPDATE',(actor,))
            s=one('SELECT authorization_revision FROM auth_sessions WHERE session_id=%s AND user_id=%s AND revoked_at IS NULL AND issued_at<=UTC_TIMESTAMP(6) AND expires_at>UTC_TIMESTAMP(6) FOR UPDATE',(session,actor))
            require(r and s and r==s,'session')
            require(one("SELECT ur.role_id FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=%s AND BINARY r.code='ADMIN' FOR UPDATE",(actor,)), 'role')
            t=one('SELECT id,status,contract_snapshot_id,vendor_id FROM tasks WHERE id=%s FOR UPDATE',(task,))
            require(t,'task')
            a=one('SELECT id,task_id,snapshot_id,vendor_id,approval_stage,decision,request_fingerprint FROM task_approvals WHERE actor_user_id=%s AND request_id=%s FOR UPDATE',(actor,request))
            if a is None: return None  # Not observed; never permission to retry an uncertain commit.
            require(a['task_id']==task and a['snapshot_id']==snapshot and a['vendor_id']==t['vendor_id'] and a['approval_stage']=='ADMIN' and a['decision']=='APPROVED' and a['request_fingerprint']==digest(['final-approval-v1',actor,task,snapshot,request]),'request mismatch')
            p=one('SELECT id FROM vendor_payables WHERE task_id=%s AND final_approval_id=%s AND snapshot_id=%s AND contract_snapshot_id=%s AND vendor_id=%s FOR UPDATE',(task,a['id'],snapshot,t['contract_snapshot_id'],t['vendor_id']))
            require(p and t['status']=='COMPLETED','inconsistent committed outcome')
            return a['id'],p['id']
    finally:
        try: conn.rollback()
        finally: conn.close()
