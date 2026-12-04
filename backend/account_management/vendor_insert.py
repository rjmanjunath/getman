from datetime import datetime
from zoneinfo import ZoneInfo

def insert_vendor(cursor, user_id, data):
    cursor.execute(
        """
        INSERT INTO vendors
        (owner_user_id, business_name,
         registration_number, status)
        VALUES (%s, %s, %s, 'PENDING')
        """,
        (
            user_id,
            data["business_name"],
            data.get("registration_number"),
        ),
    )

    vendor_id = cursor.lastrowid

    if not vendor_id:
        raise RuntimeError("Vendor insertion failed")


    public_id = (
        f"{"VENDOR"}-"
        f"{datetime.now(ZoneInfo('Asia/Kolkata')):%Y%m%d}-"
        f"{vendor_id:06d}"
    )

    cursor.execute(
        "UPDATE vendors SET public_id=%s WHERE id=%s",
        (public_id, vendor_id),
    )

    if cursor.rowcount != 1:
        raise RuntimeError("Public ID initialization failed")

    return vendor_id
