"""Draft SQL writer. Caller owns verified locks and transaction lifecycle."""
import json

class MySQLClaimWriter:
    def __init__(self, cursor):
        self.cursor = cursor

    def _write(self, sql, params):
        self.cursor.execute(sql, params)
        return self.cursor.rowcount

    def insert_assignment(self, d, now):
        n = self._write("""INSERT INTO task_assignments
            (task_id, worker_id, assignment_method, status, assigned_by_user_id, assigned_at)
            VALUES (%s,%s,'DRIVER_ACCEPTANCE','ACTIVE',%s,%s)""",
            (d['task_id'],d['driver_worker_id'],d['actor_user_id'],now))
        if type(n) is not int or n != 1:
            raise RuntimeError('Assignment insert count mismatch')
        return self.cursor.lastrowid

    def accept_offer(self,d,now):
        return self._write("""UPDATE task_offers SET status='ACCEPTED', accepted_at=%s
            WHERE id=%s AND task_id=%s AND driver_worker_id=%s AND offer_generation=%s
            AND status='PENDING' AND accepted_at IS NULL AND offered_at<=%s
            AND (expires_at IS NULL OR expires_at>%s)""",
            (now,d['offer_id'],d['task_id'],d['driver_worker_id'],d['offer_generation'],now,now))

    def revoke_competing_offers(self,d,ids,now):
        # Update all competing pending rows, including any omitted by the caller.
        # Executor checks the count; locked read layer must verify exact ID set.
        return self._write("""UPDATE task_offers SET status='REVOKED'
            WHERE task_id=%s AND offer_generation=%s AND id<>%s AND status='PENDING'""",
            (d['task_id'],d['offer_generation'],d['offer_id']))

    def transition_grant(self,d,grant_id,action,assignment_id,now):
        if action not in ('CONSUMED','SUPERSEDED','EXPIRED'):
            raise ValueError('Unsupported grant transition')
        personal=action=='CONSUMED'
        comparison='=' if personal else '<>'
        expiry='<=' if action=='EXPIRED' else '>'
        return self._write("""UPDATE task_reassignment_authorizations
            SET status=%s, closed_at=%s, consumed_assignment_id=%s
            WHERE id=%s AND task_id=%s AND vendor_id=%s AND offer_generation=%s
            AND status='ACTIVE' AND closed_at IS NULL AND consumed_assignment_id IS NULL
            AND authorized_at<=%s AND driver_worker_id """+comparison+" %s AND expires_at "+expiry+" %s",
            (action,now,assignment_id if personal else None,grant_id,d['task_id'],d['vendor_id'],d['offer_generation'],now,d['driver_worker_id'],now))

    def close_generation(self,d,now):
        return self._write("""UPDATE task_offer_generations SET status='CLOSED',closed_at=%s
            WHERE task_id=%s AND offer_generation=%s AND status='OPEN'
            AND closed_at IS NULL AND created_at<=%s""",
            (now,d['task_id'],d['offer_generation'],now))

    def mark_driver_busy(self,d,now):
        return self._write("""UPDATE workers SET availability_status='BUSY'
            WHERE id=%s AND user_id=%s AND worker_type='DRIVER'
            AND approval_status='APPROVED' AND availability_status='AVAILABLE'""",
            (d['driver_worker_id'],d['actor_user_id']))

    def mark_task_assigned(self,d,now):
        return self._write("""UPDATE tasks SET status='ASSIGNED',updated_at=%s
            WHERE id=%s AND vendor_id=%s AND task_type='GAS_FILLING' AND status='OFFERED'""",
            (now,d['task_id'],d['vendor_id']))

    def insert_task_event(self,d,assignment_id,now):
        details=json.dumps(dict(assignment_id=assignment_id,driver_worker_id=d['driver_worker_id'],offer_id=d['offer_id'],offer_generation=d['offer_generation']))
        return self._write("""INSERT INTO task_events
            (task_id,actor_user_id,event_type,previous_status,new_status,event_details,created_at)
            VALUES (%s,%s,'DRIVER_ASSIGNMENT_ACCEPTED','OFFERED','ASSIGNED',%s,%s)""",
            (d['task_id'],d['actor_user_id'],details,now))

    def insert_receipt(self,d,assignment_id,fingerprint,now):
        return self._write("""INSERT INTO driver_claim_receipts
            (actor_user_id,request_id,operation,fingerprint,task_id,driver_worker_id,offer_id,offer_generation,assignment_id,status,committed_at)
            VALUES (%s,%s,'GAS_TASK_CLAIM',%s,%s,%s,%s,%s,%s,'COMMITTED',%s)""",
            (d['actor_user_id'],d['request_id'],fingerprint,d['task_id'],d['driver_worker_id'],d['offer_id'],d['offer_generation'],assignment_id,now))
