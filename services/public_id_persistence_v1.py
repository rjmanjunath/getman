"""GETMAN V1 public ID persistence draft.

Requires isolated MySQL integration testing before deployment.
"""

from datetime import datetime, timezone

from sqlalchemy import text

from services.public_id import generate_public_id


class PublicIDPersistenceError(Exception):
    pass


TABLE_TYPES = {
    "vendors": {"vendor": "vendor"},
    "workers": {
        "driver": "driver",
        "technician": "technician",
    },
    "auctions": {"auction": "auction"},
    "tasks": {
        "gas_task": "gas_task",
        "service_task": "service_task",
    },
}


def assign_public_id(engine, table, record_type, record_id):
    """Assign a missing public ID within one transaction.

    Assumes the record already exists. A separate creation workflow
    must insert and assign the ID within the SAME transaction.
    """
    if table not in TABLE_TYPES:
        raise PublicIDPersistenceError("Unsupported table.")

    if record_type not in TABLE_TYPES[table]:
        raise PublicIDPersistenceError("Invalid record type.")

    if type(record_id) is not int or record_id <= 0:
        raise PublicIDPersistenceError("Invalid record ID.")

    with engine.begin() as conn:
        row = conn.execute(
            text(
                f"SELECT id, created_at, public_id FROM {table} "
                "WHERE id = :record_id FOR UPDATE"
            ),
            {"record_id": record_id},
        ).mappings().first()

        if not row:
            raise PublicIDPersistenceError("Record not found.")

        if row["public_id"] is not None:
            return row["public_id"]

        created_at = row["created_at"]

        if not isinstance(created_at, datetime):
            raise PublicIDPersistenceError("Invalid creation timestamp.")

        # Contract: DB DATETIME values are stored as UTC.
        # MySQL DATETIME has no timezone metadata.
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        public_id = generate_public_id(
            record_type, row["id"], created_at
        )

        result = conn.execute(
            text(
                f"UPDATE {table} SET public_id = :public_id "
                "WHERE id = :record_id AND public_id IS NULL"
            ),
            {"public_id": public_id, "record_id": record_id},
        )

        if result.rowcount != 1:
            raise PublicIDPersistenceError(
                "Public ID update affected unexpected row count."
            )

        return public_id
