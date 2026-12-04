"""GETMAN V1 driver-claim V5.

DRAFT: requires isolated MySQL concurrency testing.
Never accept worker_id directly from an untrusted API request.
"""

from sqlalchemy import text
from sqlalchemy.engine import Engine


class ClaimRejected(Exception):
    pass


def require_one_row(result, operation: str) -> None:
    if result.rowcount != 1:
        raise ClaimRejected(
            f"{operation}: expected one affected row, "
            f"got {result.rowcount}"
        )


def claim_gas_task(
    engine: Engine,
    task_id: int,
    driver_worker_id: int,
) -> int:
    if (
        type(task_id) is not int
        or type(driver_worker_id) is not int
        or task_id <= 0
        or driver_worker_id <= 0
    ):
        raise ClaimRejected("Invalid task or driver.")

    with engine.begin() as conn:
        # Preliminary lookup only: NOT authoritative.
        # Revalidate vendor_id after locking the task.
        preliminary = conn.execute(
            text("""
                SELECT vendor_id
                FROM tasks
                WHERE id = :task_id
            """),
            {"task_id": task_id},
        ).mappings().first()

        if not preliminary:
            raise ClaimRejected("Task not found.")

        # Vendor-first serialization gate.
        # Suspension must update this same vendors row.
        vendor = conn.execute(
            text("""
                SELECT id, status
                FROM vendors
                WHERE id = :vendor_id
                FOR UPDATE
            """),
            {"vendor_id": preliminary["vendor_id"]},
        ).mappings().first()

        if not vendor or vendor["status"] != "APPROVED":
            raise ClaimRejected("Vendor cannot receive assignments.")

        # Serialize all claims for this task.
        task = conn.execute(
            text("""
                SELECT id, auction_id, award_id,
                       vendor_id, task_type, status
                FROM tasks
                WHERE id = :task_id
                FOR UPDATE
            """),
            {"task_id": task_id},
        ).mappings().first()

        if not task:
            raise ClaimRejected("Task not found.")

        if (
            task["vendor_id"] != vendor["id"]
            or task["task_type"] != "GAS_FILLING"
            or task["status"] != "OFFERED"
        ):
            raise ClaimRejected("Task is not available.")

        # Verify the approved award belongs to this auction,
        # and its winning bid belongs to the winning vendor.
        award = conn.execute(
            text("""
                SELECT a.id
                FROM auction_awards a
                JOIN auction_bids b
                  ON b.id = a.winning_bid_id
                 AND b.auction_id = a.auction_id
                 AND b.vendor_id = a.winning_vendor_id
                JOIN auctions au
                  ON au.id = a.auction_id
                WHERE a.id = :award_id
                  AND a.auction_id = :auction_id
                  AND a.winning_vendor_id = :vendor_id
                  AND a.status = 'APPROVED'
                  AND au.status = 'AWARDED'
                  AND au.auction_type = 'GAS_FILLING'
                FOR UPDATE
            """),
            {
                "award_id": task["award_id"],
                "auction_id": task["auction_id"],
                "vendor_id": task["vendor_id"],
            },
        ).first()

        if not award:
            raise ClaimRejected("Winning award is invalid.")

        # Serialize claims by this worker across different tasks.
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
                WHERE vw.worker_id = :worker_id
                  AND vw.vendor_id = :vendor_id
                  AND vw.membership_status = 'ACTIVE'
                FOR UPDATE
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
                FOR UPDATE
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

        update_result = conn.execute(
            text("""
                UPDATE task_offers
                SET status = 'ACCEPTED',
                    accepted_at = CURRENT_TIMESTAMP(6)
                WHERE id = :offer_id
                  AND status = 'PENDING'
            """),
            {"offer_id": offer[0]},
        )
        require_one_row(update_result, "Accept offer")

        conn.execute(
            text("""
                UPDATE task_offers
                SET status = 'REVOKED'
                WHERE task_id = :task_id
                  AND status = 'PENDING'
            """),
            {"task_id": task_id},
        )

        update_result = conn.execute(
            text("""
                UPDATE workers
                SET availability_status = 'BUSY'
                WHERE id = :worker_id
                  AND availability_status = 'AVAILABLE'
            """),
            {"worker_id": driver_worker_id},
        )
        require_one_row(update_result, "Mark driver busy")

        update_result = conn.execute(
            text("""
                UPDATE tasks
                SET status = 'ASSIGNED'
                WHERE id = :task_id
                  AND status = 'OFFERED'
            """),
            {"task_id": task_id},
        )
        require_one_row(update_result, "Assign task")

        conn.execute(
            text("""
                INSERT INTO task_events
                    (task_id, event_type,
                     previous_status, new_status,
                     event_details)
                VALUES
                    (:task_id, 'DRIVER_CLAIMED',
                     'OFFERED', 'ASSIGNED',
                     JSON_OBJECT(
                         'worker_id', :worker_id,
                         'assignment_id', :assignment_id
                     ))
            """),
            {
                "task_id": task_id,
                "worker_id": driver_worker_id,
                "assignment_id": result.lastrowid,
            },
        )

        return result.lastrowid
