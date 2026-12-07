"""Database-controlled public reference allocation.

Caller must own an explicit active transaction.
"""

import re

from datetime import datetime


ENTITY_TYPES = frozenset({
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
    "AUCTION",
    "TASK",
})

MAX_SEQUENCE = 18446744073709551615


def allocate_public_id(cursor, entity_type):

    if (
        type(entity_type) is not str
        or entity_type not in ENTITY_TYPES
    ):
        raise ValueError(
            "Invalid public reference entity"
        )

    cursor.execute(
        "SET @getman_public_id = NULL"
    )

    cursor.execute(
        """
        CALL getman_allocate_public_id(
            %s,@getman_public_id
        )
        """,
        (entity_type,),
    )

    # Drain all stored procedure result sets.
    while cursor.nextset():
        pass

    cursor.execute(
        """
        SELECT @getman_public_id AS public_id
        """
    )

    row = cursor.fetchone()

    if isinstance(row,dict):
        value = row.get("public_id")

    elif isinstance(row,(tuple,list)) and len(row) == 1:
        value = row[0]

    else:
        value = None

    if type(value) is not str:
        raise RuntimeError(
            "Database reference allocation failed"
        )

    if len(value) > 40:
        raise RuntimeError(
            "Database reference exceeds storage limit"
        )

    match = re.fullmatch(
        rf"{entity_type}-([0-9]{{8}})-([0-9]{{6,20}})",
        value,
    )

    if match is None:
        raise RuntimeError(
            "Invalid database reference format"
        )

    date_part,serial = match.groups()

    try:
        datetime.strptime(date_part,"%Y%m%d")
    except ValueError as exc:
        raise RuntimeError(
            "Invalid database reference date"
        ) from exc

    number = int(serial)

    if (
        not 1 <= number <= MAX_SEQUENCE
        or serial != f"{number:06d}"
    ):
        raise RuntimeError(
            "Invalid database reference sequence"
        )

    return value
