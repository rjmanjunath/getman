
"""Offline extension. Trusted locks and transaction required."""
import json
from datetime import datetime,timedelta

from services.reassignment_mysql_core_writer_candidate import (
    MySQLRenewalCoreWriter,RenewalRepositoryDenied
)
from services.reassignment_authority_receipt_writer_candidate import (
    AuthorityReceiptWriter
)

class MySQLRenewalExtendedWriter(MySQLRenewalCoreWriter):

    def insert_authority_receipt(self,d,aid,fingerprint,now):
        e=d['evidence']

        if d.get('renewal_authorized') is not True:
            raise RenewalRepositoryDenied("Renewal not authorized")

        shared=dict(
            task_id=d['task_id'],
            vendor_id=d['vendor_id'],
            driver_worker_id=d['driver_worker_id'],
            cancellation_id=d['cancellation_id'],
            offer_generation=d['next_generation'],
            request_id=d['request_id'],
            request_fingerprint=fingerprint,
            reason=d['reason'],
            authorized_at=now,
            expires_at=d['expires_at']
        )

        grant=dict(
            shared,id=aid,
            authorized_by_user_id=d['actor_user_id'],
            authorized_by_role=d['actor_role'],
            status='ACTIVE',
            closed_at=None,
            consumed_assignment_id=None
        )

        receipt=dict(
            shared,
            authorization_id=aid,
            actor_user_id=d['actor_user_id'],
            actor_role=d['actor_role'],
            actor_session_id=d['actor_session_id'],
            authorization_revision=d['authorization_revision'],
            operation='GAS_TASK_AUTHORIZE_REASSIGNMENT',
            account_active_at_authorization=e['account_active'],
            session_valid_at_authorization=e['session_verified'],
            revision_current_at_authorization=e['revision_verified'],
            role_verified_at_authorization=e['role_verified'],
            winning_vendor_verified_at_authorization=e['winning_vendor_eligible'],
            resource_verified_at_authorization=all(
                e.get(k) is True for k in (
                    'task_verified','reservation_verified',
                    'history_verified','cancellation_verified'
                )
            ),
            winning_vendor_owned_at_authorization=e['winning_vendor_owned']
        )

        return AuthorityReceiptWriter(self.cursor).insert(grant,receipt)

    def insert_offer(self,offer):
        for k in ('task_id','driver_worker_id','offer_generation'):
            v=offer[k]
            if type(v) is not int or not 0<v<2**64:
                raise RenewalRepositoryDenied("Invalid offer identity")

        start=offer['offered_at']
        end=offer['expires_at']

        if (
            offer['status']!='PENDING'
            or type(start) is not datetime
            or type(end) is not datetime
            or start.tzinfo is not None
            or end.tzinfo is not None
            or end-start!=timedelta(minutes=30)
        ):
            raise RenewalRepositoryDenied("Invalid offer lifecycle")

        return self._insert("""
            INSERT INTO task_offers
            (task_id,driver_worker_id,offer_generation,
             status,offered_at,accepted_at,expires_at)
            VALUES (%s,%s,%s,'PENDING',%s,NULL,%s)
        """,(
            offer['task_id'],offer['driver_worker_id'],
            offer['offer_generation'],start,end
        ))

    def insert_audit(self,d,aid,now):
        if (
            d.get('renewal_authorized') is not True
            or d['actor_role'] not in ('ADMIN','VENDOR')
            or d['task_status'] not in ('AWAITING_ASSIGNMENT','OFFERED')
        ):
            raise RenewalRepositoryDenied("Invalid audit decision")

        details=json.dumps(dict(
            authorization_id=aid,
            cancellation_id=d['cancellation_id'],
            driver_worker_id=d['driver_worker_id'],
            vendor_id=d['vendor_id'],
            actor_role=d['actor_role'],
            previous_generation=d['current_generation'],
            offer_generation=d['next_generation'],
            request_id=d['request_id'],
            automatic_assignment=False
        ),sort_keys=True)

        return self._insert("""
            INSERT INTO task_events
            (task_id,actor_user_id,event_type,
             previous_status,new_status,event_details,created_at)
            VALUES (%s,%s,'DRIVER_REASSIGNMENT_AUTHORIZED',
                    %s,'OFFERED',%s,%s)
        """,(d['task_id'],d['actor_user_id'],
             d['task_status'],details,now))

    def insert_notification(self,d,offer,oid,now):
        raise RenewalRepositoryDenied(
            "HOLD: Transactional notification outbox pending"
        )
