
"""Draft transactional notification persistence.

No external delivery.
Caller owns verified locks, evidence and transaction.
"""

from datetime import datetime,timedelta

from services.reassignment_mysql_extended_writer_candidate import (
    MySQLRenewalExtendedWriter,
    RenewalRepositoryDenied
)

RECIPIENT_FIELD = 'recipient_user_id'
OFFLINE_FIELD = 'offline'

def valid_id(value):
    return type(value) is int and 0<value<2**64

class MySQLRenewalNotificationWriter(MySQLRenewalExtendedWriter):

    def insert_notification(self,d,offer,oid,now):

        if d.get('renewal_authorized') is not True:
            raise RenewalRepositoryDenied("Unauthorized renewal")

        task_id=offer.get('task_id')
        generation=offer.get('offer_generation')
        driver_id=offer.get('driver_worker_id')
        recipient=offer.get(RECIPIENT_FIELD)
        offline=offer.get(OFFLINE_FIELD)

        if not all(valid_id(v) for v in (
            task_id,generation,driver_id,recipient,oid
        )):
            raise RenewalRepositoryDenied("Invalid notification identity")

        if (
            task_id!=d['task_id']
            or generation!=d['next_generation']
        ):
            raise RenewalRepositoryDenied("Offer decision mismatch")

        if type(offline) is not bool:
            raise RenewalRepositoryDenied("Invalid offline flag")

        start=offer.get('offered_at')
        end=offer.get('expires_at')

        if (
            offer.get('status')!='PENDING'
            or type(now) is not datetime
            or type(start) is not datetime
            or type(end) is not datetime
            or now.tzinfo is not None
            or start.tzinfo is not None
            or end.tzinfo is not None
            or start!=now
            or end-start!=timedelta(minutes=30)
        ):
            raise RenewalRepositoryDenied("Invalid notification lifecycle")

        return self._insert("""
            INSERT INTO task_notification_outbox
            (
                task_id,offer_generation,offer_id,
                driver_worker_id,recipient_user_id,
                event_type,recipient_was_offline,
                status,attempt_count,
                created_at,expires_at,next_attempt_at,
                lease_token,lease_expires_at,
                delivered_at,closed_at,last_error_code
            )
            VALUES (
                %s,%s,%s,%s,%s,
                'DRIVER_REASSIGNMENT_OFFER',%s,
                'PENDING',0,
                %s,%s,%s,
                NULL,NULL,NULL,NULL,NULL
            )
        """,(
            task_id,generation,oid,
            driver_id,recipient,int(offline),
            now,end,now
        ))
