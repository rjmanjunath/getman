"""Account approval status changes inside a transaction."""

from .locked_approval_target_v2 import LockedApprovalTarget


def update_one(cursor, sql, params):

    cursor.execute(sql, params)

    if cursor.rowcount != 1:
        raise ValueError(
            "Approval state changed; refresh account"
        )


def write_approval_status(cursor, *, target):

    if type(target) is not LockedApprovalTarget:
        raise ValueError("Invalid approval target")

    decision = target.decision

    if (
        decision.account_status != "ACTIVE"
        or decision.business_status != "APPROVED"
        or decision.target_role != target.role
    ):
        raise ValueError("Invalid approval decision")

    if target.role == "VENDOR":

        if (
            target.worker_id is not None
            or target.membership_id is not None
        ):
            raise ValueError("Invalid vendor target")

        update_one(
            cursor,
            """
            UPDATE vendors
            SET status='APPROVED'
            WHERE id=%s
            AND owner_user_id=%s
            AND status='PENDING'
            """,
            (target.vendor_id,target.user_id),
        )

    elif target.role in ("DRIVER","TECHNICIAN"):

        if (
            decision.membership_status != "ACTIVE"
            or decision.availability_status != "OFFLINE"
        ):
            raise ValueError("Invalid worker decision")

        update_one(
            cursor,
            """
            UPDATE workers
            SET approval_status='APPROVED'
            WHERE id=%s
            AND user_id=%s
            AND worker_type=%s
            AND approval_status='PENDING'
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
            SET membership_status='ACTIVE'
            WHERE id=%s
            AND worker_id=%s
            AND vendor_id=%s
            AND membership_status='PENDING'
            """,
            (
                target.membership_id,
                target.worker_id,
                target.vendor_id,
            ),
        )

    else:
        raise ValueError("Unsupported approval target")

    update_one(
        cursor,
        """
        UPDATE users
        SET status='ACTIVE',
            updated_at=UTC_TIMESTAMP(6)
        WHERE id=%s
        AND status='PENDING'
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

    return {
        "user_id":str(target.user_id),
        "role":target.role,
        "status":"ACTIVE",
        "public_id":target.public_id,
    }
