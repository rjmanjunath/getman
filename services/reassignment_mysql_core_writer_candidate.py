
"""Offline SQL candidate. Caller owns locks and transaction."""

class RenewalRepositoryDenied(RuntimeError):
    pass


class MySQLRenewalCoreWriter:

    def __init__(self,cursor):
        self.cursor=cursor

    def _one(self,sql,params):
        self.cursor.execute(sql,params)
        n=self.cursor.rowcount
        if type(n) is not int or n!=1:
            raise RenewalRepositoryDenied("Affected row mismatch")
        return n

    def _insert(self,sql,params):
        self._one(sql,params)
        n=self.cursor.lastrowid
        if type(n) is not int or not 0<n<2**64:
            raise RenewalRepositoryDenied("Invalid inserted ID")
        return n

    def revoke_offer(self,d,oid,now):
        return self._one("""
            UPDATE task_offers
            SET status='REVOKED'
            WHERE id=%s AND task_id=%s
            AND offer_generation=%s
            AND status='PENDING'
            AND accepted_at IS NULL
            AND offered_at<=%s
        """,(oid,d['task_id'],d['current_generation'],now))

    def close_generation(self,d,now):
        return self._one("""
            UPDATE task_offer_generations
            SET status='CLOSED',closed_at=%s
            WHERE task_id=%s AND offer_generation=%s
            AND status='OPEN' AND closed_at IS NULL
            AND created_at<=%s
        """,(now,d['task_id'],d['current_generation'],now))

    def close_authorization(self,d,transition,now):
        aid,status=transition

        if status not in ('SUPERSEDED','EXPIRED'):
            raise RenewalRepositoryDenied("Invalid transition")

        expiry='<=' if status=='EXPIRED' else '>'

        return self._one("""
            UPDATE task_reassignment_authorizations
            SET status=%s,closed_at=%s
            WHERE id=%s AND task_id=%s AND vendor_id=%s
            AND offer_generation=%s
            AND status='ACTIVE' AND closed_at IS NULL
            AND consumed_assignment_id IS NULL
            AND authorized_at<=%s
            AND expires_at """+expiry+""" %s
        """,(status,now,aid,d['task_id'],d['vendor_id'],
             d['current_generation'],now,now))

    def insert_generation(self,d,now):
        if d['next_generation']!=d['current_generation']+1:
            raise RenewalRepositoryDenied("Generation mismatch")

        return self._one("""
            INSERT INTO task_offer_generations
            (task_id,offer_generation,status,created_at,closed_at)
            VALUES (%s,%s,'OPEN',%s,NULL)
        """,(d['task_id'],d['next_generation'],now))

    def insert_authorization(self,d,fingerprint,now):
        if d['actor_role'] not in ('ADMIN','VENDOR'):
            raise RenewalRepositoryDenied("Invalid actor role")

        if d['expires_at']<=now:
            raise RenewalRepositoryDenied("Expired authorization")

        return self._insert("""
            INSERT INTO task_reassignment_authorizations
            (task_id,vendor_id,driver_worker_id,cancellation_id,
             authorized_by_user_id,authorized_by_role,
             offer_generation,request_id,request_fingerprint,
             reason,status,authorized_at,expires_at,
             closed_at,consumed_assignment_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                    'ACTIVE',%s,%s,NULL,NULL)
        """,(d['task_id'],d['vendor_id'],d['driver_worker_id'],
             d['cancellation_id'],d['actor_user_id'],d['actor_role'],
             d['next_generation'],d['request_id'],fingerprint,
             d['reason'],now,d['expires_at']))

    def mark_task_offered(self,d,now):
        if d['task_status'] not in ('AWAITING_ASSIGNMENT','OFFERED'):
            raise RenewalRepositoryDenied("Invalid task state")

        return self._one("""
            UPDATE tasks SET status='OFFERED',updated_at=%s
            WHERE id=%s AND vendor_id=%s
            AND task_type='GAS_FILLING' AND status=%s
        """,(now,d['task_id'],d['vendor_id'],d['task_status']))
