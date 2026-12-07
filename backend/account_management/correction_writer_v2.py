"""Apply validated profile corrections inside a transaction."""

from .locked_resubmission_target_v2 import (
    LockedResubmissionTarget,
    one,
)

from .correction_input_v2 import (
    validate_correction_input,
)


COMMON_FIELDS = {
    "full_name": ("users","full_name"),
    "email": ("users","email"),
    "phone": ("users","phone"),
    "date_of_birth": (
        "user_profiles","date_of_birth"
    ),
}

ROLE_FIELDS = {
    "VENDOR": {
        "business_name": (
            "vendors","business_name"
        ),
        "registration_number": (
            "vendors","registration_number"
        ),
        "business_address": (
            "vendor_profiles","business_address"
        ),
        "gst_number": (
            "vendor_profiles","gstin"
        ),
        "contact_person": (
            "vendor_profiles","contact_person"
        ),
        "contact_person_mobile": (
            "vendor_profiles","contact_person_mobile"
        ),
    },
    "DRIVER": {
        "licence_number": (
            "driver_licences","licence_number"
        ),
        "licence_expiry_date": (
            "driver_licences","expiry_date"
        ),
    },
    "TECHNICIAN": {
        "residential_address": (
            "user_profiles","residential_address"
        ),
        "certification_id": (
            "technician_profiles","certification_id"
        ),
    },
}


def write_account_corrections(
    cursor,
    *,
    target,
    request_data,
):

    if type(target) is not LockedResubmissionTarget:

        raise ValueError("Invalid correction target")

    values = validate_correction_input(
        target.role,
        request_data,
    )

    mapping = COMMON_FIELDS | ROLE_FIELDS[target.role]

    identities = {
        "users": ("id",target.user_id),
        "user_profiles": ("user_id",target.user_id),
        "vendors": ("id",target.vendor_id),
        "vendor_profiles": (
            "vendor_id",target.vendor_id
        ),
        "driver_licences": (
            "worker_id",target.worker_id
        ),
        "technician_profiles": (
            "worker_id",target.worker_id
        ),
    }

    grouped = {}

    for field,value in values.items():

        if field not in mapping:

            raise ValueError(
                "Unsupported correction field"
            )

        table,column = mapping[field]

        grouped.setdefault(table,[]).append(
            (field,column,value)
        )

    changed = []

    for table in sorted(grouped):

        fields = grouped[table]

        identity_column,identity = identities[table]

        if identity is None:

            raise ValueError(
                "Correction identity unavailable"
            )

        columns = ",".join(
            f"`{column}`"
            for _,column,_ in fields
        )

        existing = one(
            cursor,
            f"""
            SELECT {columns}
            FROM `{table}`
            WHERE `{identity_column}`=%s
            FOR UPDATE
            """,
            (identity,),
        )

        updates = [
            (field,column,value)
            for (field,column,value),old
            in zip(fields,existing)
            if old != value
        ]

        if not updates:

            continue

        assignments = ",".join(
            f"`{column}`=%s"
            for _,column,_ in updates
        )

        parameters = tuple(
            value for _,_,value in updates
        ) + (identity,)

        cursor.execute(
            f"""
            UPDATE `{table}`
            SET {assignments}
            WHERE `{identity_column}`=%s
            """,
            parameters,
        )

        if cursor.rowcount not in (0,1):

            raise RuntimeError(
                "Unexpected correction row count"
            )

        updated = one(
            cursor,
            f"""
            SELECT {columns}
            FROM `{table}`
            WHERE `{identity_column}`=%s
            FOR UPDATE
            """,
            (identity,),
        )

        if tuple(updated) != tuple(
            value for _,_,value in fields
        ):

            raise RuntimeError(
                "Correction verification failed"
            )

        changed.extend(
            field for field,_,_ in updates
        )

    if not changed:

        raise ValueError(
            "At least one actual correction required"
        )

    return tuple(sorted(changed))
