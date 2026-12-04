"""GETMAN V1 public ID persistence V2.

DRAFT ONLY: requires isolated MySQL integration testing.
The caller owns the transaction.
Database DATETIME values are assumed to represent UTC.
"""

from datetime import datetime, timezone

from sqlalchemy import text

from services.public_id import generate_public_id


class PublicIDPersistenceError(Exception):
    pass


TABLE_CONFIG = {
    "vendors": (None, {None: "vendor"}),
    "workers": (
        "worker_type",
        {"DRIVER": "driver", "TECHNICIAN": "technician"},
    ),
    "auctions": (None, {None: "auction"}),
    "tasks": (
        "task_type",
        {"GAS_FILLING": "gas_task", "SERVICE": "service_task"},
    ),
}


def assign_public_id_in_transaction(conn, table, record_id):
    """Assign an immutable public ID using the caller's transaction.

    The caller must create the record in this same transaction
    when atomic record creation is required.
    """
    if table not in TABLE_CONFIG:
        raise PublicIDPersistenceError("Unsupported table.")

    if type(record_id) is not int or record_id <= 0:
        raise PublicIDPersistenceError("Invalid record ID.")

    type_column, type_map = TABLE_CONFIG[table]

    columns = "id, created_at, public_id"
    if type_column:
        columns += f", {type_column}"

    row = conn.execute(
        text(
            f"SELECT {columns} FROM {table} "
            "WHERE id = :record_id FOR UPDATE"
        ),
        {"record_id": record_id},
    ).mappings().first()

    if not row:
        raise PublicIDPersistenceError("Record not found.")

    stored_type = row[type_column] if type_column else None

    if stored_type not in type_map:
        raise PublicIDPersistenceError("Invalid stored record type.")

    record_type = type_map[stored_type]

    created_at = row["created_at"]
    if not isinstance(created_at, datetime):
        raise PublicIDPersistenceError("Invalid creation timestamp.")

    # Contract: naive MySQL DATETIME values represent UTC.
    # This assumption must be verified before database use.
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    expected_id = generate_public_id(
        record_type, row["id"], created_at
    )

    if row["public_id"] is not None:
        if row["public_id"] != expected_id:
            raise PublicIDPersistenceError(
                "Existing public ID does not match stored record."
            )
        return row["public_id"]

    result = conn.execute(
        text(
            f"UPDATE {table} SET public_id = :public_id "
            "WHERE id = :record_id AND public_id IS NULL"
        ),
        {"public_id": expected_id, "record_id": record_id},
    )

    if result.rowcount != 1:
        raise PublicIDPersistenceError(
            "Public ID update affected unexpected row count."
        )

    return expected_id


def assign_public_id(engine, table, record_id):
    """Standalone transaction wrapper for existing records."""
    with engine.begin() as conn:
        return assign_public_id_in_transaction(
            conn, table, record_id
        )
