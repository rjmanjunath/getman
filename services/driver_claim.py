"""GETMAN V1 driver claim service.

DRAFT ONLY. Requires isolated database integration testing.
The caller must provide an authenticated driver worker identity.
"""

from sqlalchemy import text
from sqlalchemy.engine import Engine


class ClaimRejected(Exception):
    pass


def claim_gas_task(
    engine: Engine,
    task_id: int,
    driver_worker_id: int,
) -> int:
    """Atomically claim one gas-filling task.

    Returns the assignment ID.
    Raises ClaimRejected when eligibility or state checks fail.
    """

    if task_id <= 0 or driver_worker_id <= 0:
        raise ClaimRejected("Invalid task or driver.")

    with engine.begin() as conn:
        # Lock the task first. All claim attempts must use
        # this same lock order to avoid competing winners.
        task = conn.execute(
            text("""
                SELECT t.id, t.vendor_id, t.status,
                       t.task_type, a.status AS award_status
                FROM tasks t
                JOIN auction_awards a ON a.id = t.award_id
                WHERE t.id = :task_id
                FOR UPDATE
            """),
            {"task_id": task_id},
        ).mappings().first()

        if not task:
            raise ClaimRejected("Task not found.")

        if (
            task["task_type"] != "GAS_FILLING"
            or task["status"] != "OFFERED"
            or task["award_status"] != "APPROVED"
        ):
            raise ClaimRejected("Task is not available.")

        # Lock worker row to serialize concurrent attempts
        # by the same driver across different tasks.
        worker = conn.execute(
            text("""
                SELECT id, worker_type,
                       approval_status, availability_status
                FROM workers
                WHERE id = :worker_id
                FOR UPDATE
            """),
            {"worker_id": driver_worker_id},
        ).mappings().first()

        if not worker or (
            worker["worker_type"] != "DRIVER"
            or worker["approval_status"] != "APPROVED"
            or worker["availability_status"] != "AVAILABLE"
        ):
            raise ClaimRejected("Driver is not eligible.")

        membership = conn.execute(
            text("""
                SELECT vw.id
                FROM vendor_workers vw
                JOIN vendors v ON v.id = vw.vendor_id
                WHERE vw.worker_id = :worker_id
                  AND vw.vendor_id = :vendor_id
                  AND vw.membership_status = 'ACTIVE'
                  AND v.status = 'APPROVED'
                LIMIT 1
            """),
            {
                "worker_id": driver_worker_id,
                "vendor_id": task["vendor_id"],
            },
        ).first()

        if not membership:
            raise ClaimRejected("Vendor membership is invalid.")

        offer = conn.execute(
            text("""
                SELECT id
                FROM task_offers
                WHERE task_id = :task_id
                  AND driver_worker_id = :worker_id
                  AND status = 'PENDING'
                  AND (
                      expires_at IS NULL
                      OR expires_at > CURRENT_TIMESTAMP(6)
                  )
                FOR UPDATE
            """),
            {
                "task_id": task_id,
                "worker_id": driver_worker_id,
            },
        ).first()

        if not offer:
            raise ClaimRejected("No valid pending offer.")

        active = conn.execute(
            text("""
                SELECT id
                FROM task_assignments
                WHERE worker_id = :worker_id
                  AND status = 'ACTIVE'
                LIMIT 1
            """),
            {"worker_id": driver_worker_id},
        ).first()

        if active:
            raise ClaimRejected("Driver already has an active task.")

        result = conn.execute(
            text("""
                INSERT INTO task_assignments
                    (task_id, worker_id, assignment_method)
                VALUES
                    (:task_id, :worker_id, 'DRIVER_ACCEPTANCE')
            """),
            {
                "task_id": task_id,
                "worker_id": driver_worker_id,
            },
        )

        conn.execute(
            text("""
                UPDATE task_offers
                SET status = 'ACCEPTED',
                    accepted_at = CURRENT_TIMESTAMP(6)
                WHERE id = :offer_id
            """),
            {"offer_id": offer[0]},
        )

        conn.execute(
            text("""
                UPDATE task_offers
                SET status = 'REVOKED'
                WHERE task_id = :task_id
                  AND status = 'PENDING'
            """),
            {"task_id": task_id},
        )

        conn.execute(
            text("""
                UPDATE workers
                SET availability_status = 'BUSY'
                WHERE id = :worker_id
            """),
            {"worker_id": driver_worker_id},
        )

        conn.execute(
            text("""
                UPDATE tasks
                SET status = 'ASSIGNED'
                WHERE id = :task_id
            """),
            {"task_id": task_id},
        )

        conn.execute(
            text("""
                INSERT INTO task_events
                    (task_id, event_type, new_status, event_details)
                VALUES
                    (:task_id, 'DRIVER_CLAIMED', 'ASSIGNED',
                     JSON_OBJECT('worker_id', :worker_id))
            """),
            {
                "task_id": task_id,
                "worker_id": driver_worker_id,
            },
        )

        return result.lastrowid
