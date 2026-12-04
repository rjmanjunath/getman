"""Extended transaction-owned claim acquisition.

Requires V4 orchestration and parent serialization gates.
"""

from services.driver_claim_sql_acquisition_v2_candidate import (
    ClaimSQLAcquisition, require, number
)
from services.driver_claim_event_authority_reader_v6_candidate import normalize_details

QUERIES={
    "WORKER":(
        "SELECT id, user_id, worker_type, approval_status, availability_status "
        "FROM workers WHERE id=%s FOR UPDATE"
    ),
    "ASSIGNMENT":(
        "SELECT id, task_id, worker_id, assignment_method, status, "
        "assigned_by_user_id, assigned_at, ended_at, end_reason "
        "FROM task_assignments WHERE id=%s FOR UPDATE"
    ),
    "TASK_EVENT":(
        "SELECT id, task_id, actor_user_id, event_type, previous_status, "
        "new_status, event_details, created_at "
        "FROM task_events WHERE id=%s FOR UPDATE"
    ),
    "CANCELLATION":(
        "SELECT id, task_id, vendor_id, driver_worker_id, assignment_id, "
        "cancellation_event_id, cancelled_by_user_id, reason, cancelled_at "
        "FROM task_driver_cancellations WHERE id=%s FOR UPDATE"
    ),
    "OFFER_GENERATION":(
        "SELECT task_id, offer_generation, status, created_at, closed_at "
        "FROM task_offer_generations "
        "WHERE task_id=%s AND offer_generation=%s FOR UPDATE"
    ),
    "OFFER":(
        "SELECT id, task_id, driver_worker_id, offer_generation, status, "
        "offered_at, accepted_at, expires_at "
        "FROM task_offers WHERE id=%s FOR UPDATE"
    ),
}

class ClaimSQLAcquisitionV3(ClaimSQLAcquisition):
    def acquire(self,resource,identity,qualifier=None):
        if resource not in QUERIES:
            return super().acquire(resource,identity,qualifier)

        number(identity)

        if resource=="OFFER_GENERATION":
            require(identity==self._task_id)
            number(qualifier,zero=True)
            row=self._read(QUERIES[resource],(identity,qualifier))
            require(number(row["task_id"])==identity)
            require(number(row["offer_generation"],zero=True)==qualifier)
            return row

        require(qualifier is None)
        row=self._read(QUERIES[resource],(identity,))
        require(number(row["id"])==identity)

        if resource=="WORKER":
            number(row["user_id"])
            return row

        if resource=="ASSIGNMENT":
            number(row["task_id"])
            number(row["worker_id"])
            return row

        require(number(row["task_id"])==self._task_id)

        if resource=="TASK_EVENT":
            row["event_details"]=normalize_details(row["event_details"])

        return row
