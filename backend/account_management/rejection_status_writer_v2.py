"""Transactional rejection status updates."""

from .locked_approval_target_v2 import LockedApprovalTarget

from .account_rejection_policy_v2 import (
    RejectionDecision,
    validate_rejection_reason,
)

from .approval_status_writer_v2 import update_one

from .approval_token_revocation_v2 import (
    revoke_approval_refresh_tokens,
)


def write_rejection_status(
    cursor,
    *,
    target,
    decision,
):

    if type(target) is not LockedApprovalTarget:
        raise ValueError("Invalid rejection target")

    if type(decision) is not RejectionDecision:
        raise ValueError("Invalid rejection decision")

    validate_rejection_reason(decision.reason)

    if (
        decision.target_role != target.role
        or decision.account_status != "DISABLED"
        or decision.business_status != "REJECTED"
    ):
        raise ValueError("Invalid rejection status")

    if target.role == "VENDOR":

        if (
            target.worker_id is not None
            or target.membership_id is not None
            or decision.membership_status is not None
            or decision.availability_status is not None
        ):
            raise ValueError("Invalid vendor rejection")

        update_one(
            cursor,
            """
            UPDATE vendors
            SET status='REJECTED'
            WHERE id=%s
            AND owner_user_id=%s
            AND status='PENDING'
            """,
            (
                target.vendor_id,
                target.user_id,
            ),
        )

    elif target.role in ("DRIVER","TECHNICIAN"):

        if (
            decision.membership_status != "INACTIVE"
            or decision.availability_status != "OFFLINE"
        ):
            raise ValueError("Invalid worker rejection")

        update_one(
            cursor,
            """
            UPDATE workers
            SET approval_status='REJECTED'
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
            SET membership_status='INACTIVE'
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
        raise ValueError("Unsupported rejection role")

    update_one(
        cursor,
        """
        UPDATE users
        SET status='DISABLED',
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
        (
            target.user_id,
            target.revision,
        ),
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
        "status":"DISABLED",
        "approval_status":"REJECTED",
        "public_id":target.public_id,
    }
