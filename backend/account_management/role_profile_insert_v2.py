"""Role-specific account profiles.

Caller must own the active database transaction.
"""

from .organization_policy_v2 import valid_id


def require_inserted(cursor):

    if cursor.rowcount != 1:
        raise RuntimeError(
            "Role profile insertion failed"
        )


def insert_vendor_profile(
    cursor,
    *,
    vendor_id,
    data,
):

    if not valid_id(vendor_id):
        raise ValueError("Invalid vendor ID")

    if type(data) is not dict:
        raise ValueError("Invalid vendor profile")

    cursor.execute(
        """
        INSERT INTO vendor_profiles (
            vendor_id,
            business_address,
            gstin,
            contact_person,
            contact_person_mobile
        )
        VALUES (%s,%s,%s,%s,%s)
        """,
        (
            vendor_id,
            data["business_address"],
            data.get("gst_number"),
            data.get("contact_person"),
            data.get("contact_person_mobile"),
        ),
    )

    require_inserted(cursor)


def require_worker_type(
    cursor,
    *,
    worker_id,
    expected_role,
):

    if not valid_id(worker_id):
        raise ValueError("Invalid worker ID")

    if expected_role not in (
        "DRIVER",
        "TECHNICIAN",
    ):
        raise ValueError("Invalid worker type")

    cursor.execute(
        """
        SELECT worker_type
        FROM workers
        WHERE id=%s
        FOR UPDATE
        """,
        (worker_id,),
    )

    row = cursor.fetchone()

    if isinstance(row, dict):
        actual_role = row.get("worker_type")

    elif isinstance(row, (tuple, list)) and len(row) == 1:
        actual_role = row[0]

    else:
        actual_role = None

    if actual_role != expected_role:
        raise PermissionError(
            "Worker type mismatch"
        )


def insert_driver_profile(
    cursor,
    *,
    worker_id,
    data,
):

    if type(data) is not dict:
        raise ValueError("Invalid driver profile")

    require_worker_type(
        cursor,
        worker_id=worker_id,
        expected_role="DRIVER",
    )

    cursor.execute(
        """
        INSERT INTO driver_licences (
            worker_id,
            licence_number,
            expiry_date
        )
        VALUES (%s,%s,%s)
        """,
        (
            worker_id,
            data["licence_number"],
            data.get("licence_expiry_date"),
        ),
    )

    require_inserted(cursor)


def insert_technician_profile(
    cursor,
    *,
    worker_id,
    data,
):

    if type(data) is not dict:
        raise ValueError("Invalid technician profile")

    require_worker_type(
        cursor,
        worker_id=worker_id,
        expected_role="TECHNICIAN",
    )

    cursor.execute(
        """
        INSERT INTO technician_profiles (
            worker_id,
            certification_id
        )
        VALUES (%s,%s)
        """,
        (
            worker_id,
            data.get("certification_id"),
        ),
    )

    require_inserted(cursor)
