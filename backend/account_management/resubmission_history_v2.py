"""Record account correction and resubmission history."""

import json

from .locked_resubmission_target_v2 import (
    LockedResubmissionTarget,
)

from .correction_writer_v2 import (
    COMMON_FIELDS,
    ROLE_FIELDS,
)


def write_resubmission_history(
    cursor,
    *,
    target,
    changed_fields,
):

    if type(target) is not LockedResubmissionTarget:

        raise ValueError("Invalid resubmission target")

    if (
        type(changed_fields) is not tuple
        or not changed_fields
        or not all(
            type(field) is str
            for field in changed_fields
        )
    ):

        raise ValueError("Invalid correction evidence")

    allowed = (
        COMMON_FIELDS | ROLE_FIELDS[target.role]
    )

    if (
        len(set(changed_fields)) != len(changed_fields)
        or not set(changed_fields).issubset(allowed)
    ):

        raise ValueError("Invalid corrected fields")

    reason = "Corrected account resubmitted for review"

    if target.role == "VENDOR":

        cursor.execute(
            """
            INSERT INTO vendor_status_history (
                vendor_id,
                previous_status,
                new_status,
                reason,
                actor_user_id
            )
            VALUES (%s,'REJECTED','PENDING',%s,%s)
            """,
            (
                target.vendor_id,
                reason,
                target.actor_user_id,
            ),
        )

    elif target.role in ("DRIVER","TECHNICIAN"):

        cursor.execute(
            """
            INSERT INTO worker_approval_history (
                worker_id,
                previous_status,
                new_status,
                reason,
                actor_user_id
            )
            VALUES (%s,'REJECTED','PENDING',%s,%s)
            """,
            (
                target.worker_id,
                reason,
                target.actor_user_id,
            ),
        )

    else:

        raise ValueError("Unsupported target role")

    if cursor.rowcount != 1:

        raise RuntimeError(
            "Resubmission history insertion failed"
        )

    worker = target.role != "VENDOR"

    details = {
        "source":"ROLE_AWARE_ACCOUNT_MANAGEMENT",
        "actor_role":target.actor_role,
        "creator_user_id":target.actor_user_id,
        "target_role":target.role,
        "previous_status":"DISABLED",
        "new_status":"PENDING",
        "previous_business_status":"REJECTED",
        "business_status":"PENDING",
        "approval_required":True,
        "approval_role":"ADMIN",
        "vendor_id":target.vendor_id,
        "worker_id":target.worker_id,
        "public_id":target.public_id,
        "membership_status":"PENDING" if worker else None,
        "availability_status":"OFFLINE" if worker else None,
        "previous_revision":target.revision,
        "new_revision":target.revision+1,
        "changed_fields":sorted(changed_fields),
    }

    cursor.execute(
        """
        INSERT INTO audit_events (
            actor_user_id,
            action,
            entity_type,
            entity_id,
            event_details
        )
        VALUES (
            %s,
            'ACCOUNT_RESUBMITTED',
            'USER',
            %s,
            %s
        )
        """,
        (
            target.actor_user_id,
            target.user_id,
            json.dumps(details,separators=(",",":")),
        ),
    )

    if cursor.rowcount != 1:

        raise RuntimeError(
            "Resubmission audit insertion failed"
        )
