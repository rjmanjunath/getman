"""Restore verified rejected accounts to pending review."""

from .locked_resubmission_target_v2 import (
    LockedResubmissionTarget,
)

from .approval_token_revocation_v2 import (
    revoke_approval_refresh_tokens,
)


def update_one(cursor,sql,params):

    cursor.execute(sql,params)

    if cursor.rowcount != 1:

        raise RuntimeError(
            "Resubmission state transition failed"
        )


def write_resubmission_status(
    cursor,
    *,
    target,
    decision,
):

    if type(target) is not LockedResubmissionTarget:

        raise ValueError("Invalid resubmission target")

    if not (
        decision.account_status == "PENDING"
        and decision.business_status == "PENDING"
    ):

        raise ValueError("Invalid resubmission decision")

    if target.role == "VENDOR":

        if decision.membership_status is not None:

            raise ValueError("Invalid vendor decision")

        update_one(
            cursor,
            """
            UPDATE vendors
            SET status='PENDING'
            WHERE id=%s
            AND owner_user_id=%s
            AND status='REJECTED'
            """,
            (target.vendor_id,target.user_id),
        )

    elif target.role in ("DRIVER","TECHNICIAN"):

        if not (
            decision.membership_status == "PENDING"
            and decision.availability_status == "OFFLINE"
        ):

            raise ValueError("Invalid worker decision")

        update_one(
            cursor,
            """
            UPDATE workers
            SET approval_status='PENDING'
            WHERE id=%s
            AND user_id=%s
            AND worker_type=%s
            AND approval_status='REJECTED'
            AND availability_status='OFFLINE'
            """,
            (
                target.worker_id,
                target.user_id,
                target.role,
            ),
        )

        update_one(
            cursor,
            """
            UPDATE vendor_workers
            SET membership_status='PENDING'
            WHERE id=%s
            AND worker_id=%s
            AND vendor_id=%s
            AND membership_status='INACTIVE'
            """,
            (
                target.membership_id,
                target.worker_id,
                target.vendor_id,
            ),
        )

    else:

        raise ValueError("Unsupported resubmission role")

    update_one(
        cursor,
        """
        UPDATE users
        SET status='PENDING',
            updated_at=UTC_TIMESTAMP(6)
        WHERE id=%s
        AND status='DISABLED'
        AND deleted_at IS NULL
        """,
        (target.user_id,),
    )

    update_one(
        cursor,
        """
        UPDATE auth_user_revisions
        SET authorization_revision=authorization_revision+1
        WHERE user_id=%s
        AND authorization_revision=%s
        AND authorization_revision<18446744073709551615
        """,
        (target.user_id,target.revision),
    )

    cursor.execute(
        """
        UPDATE auth_sessions
        SET revoked_at=UTC_TIMESTAMP(6)
        WHERE user_id=%s
        AND revoked_at IS NULL
        """,
        (target.user_id,),
    )

    revoke_approval_refresh_tokens(
        cursor,
        target_user_id=target.user_id,
    )

    return {
        "user_id":str(target.user_id),
        "role":target.role,
        "status":"PENDING",
        "approval_status":"PENDING",
        "public_id":target.public_id,
    }
