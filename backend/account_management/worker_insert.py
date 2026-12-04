from datetime import datetime
from zoneinfo import ZoneInfo

def insert_worker(cursor, user_id, role, vendor_id):
    if role not in ("DRIVER", "TECHNICIAN"):
        raise ValueError("Invalid worker type")

    if type(vendor_id) is not int or vendor_id <= 0:
        raise ValueError("Invalid vendor ID")

    cursor.execute(
        """
        SELECT id FROM vendors
        WHERE id = %s AND status = 'APPROVED'
        FOR UPDATE
        """,
        (vendor_id,),
    )

    if cursor.fetchone() is None:
        raise ValueError("Approved vendor required")

    cursor.execute(
        """
        INSERT INTO workers
        (user_id, worker_type, approval_status,
         availability_status)
        VALUES (%s, %s, 'PENDING', 'OFFLINE')
        """,
        (user_id, role),
    )

    worker_id = cursor.lastrowid

    if not worker_id:
        raise RuntimeError("Worker insertion failed")

    cursor.execute(
        """
        INSERT INTO vendor_workers
        (vendor_id, worker_id, membership_status)
        VALUES (%s, %s, 'PENDING')
        """,
        (vendor_id, worker_id),
    )

    if cursor.rowcount != 1:
        raise RuntimeError("Membership insertion failed")


    public_id = (
        f"{role}-"
        f"{datetime.now(ZoneInfo('Asia/Kolkata')):%Y%m%d}-"
        f"{worker_id:06d}"
    )

    cursor.execute(
        "UPDATE workers SET public_id=%s WHERE id=%s",
        (public_id, worker_id),
    )

    if cursor.rowcount != 1:
        raise RuntimeError("Public ID initialization failed")

    return worker_id
