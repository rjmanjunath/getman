"""Load and validate locked account approval targets."""

from dataclasses import dataclass

from .vendor_owner_guard_v2 import (
    verify_locked_vendor_owner,
)

from .account_approval_policy_v2 import (
    valid_id,
    APPROVAL_TARGETS,
    decide_account_approval,
    ApprovalDecision,
)


@dataclass(frozen=True)
class LockedApprovalTarget:

    user_id: int
    role: str
    revision: int
    vendor_id: int
    worker_id: int | None
    membership_id: int | None
    public_id: str
    decision: ApprovalDecision


def one(cursor, sql, params):

    cursor.execute(sql, params)

    rows = cursor.fetchall()

    if len(rows) != 1:
        raise ValueError(
            "Approval record unavailable or ambiguous"
        )

    return rows[0]


def load_locked_approval_target(
    cursor,
    *,
    actor_user_id,
    actor_role,
    target_user_id,
    target_role,
):

    if not valid_id(target_user_id):
        raise ValueError("Invalid target account")

    if not valid_id(actor_user_id):
        raise PermissionError("Invalid approval actor")

    if actor_user_id == target_user_id:
        raise PermissionError("Self approval prohibited")

    if (
        type(target_role) is not str
        or target_role not in APPROVAL_TARGETS
    ):
        raise ValueError("Unsupported approval target")

    lock = one(
        cursor,
        """
        SELECT user_id
        FROM auth_user_locks
        WHERE user_id=%s
        FOR UPDATE
        """,
        (target_user_id,),
    )

    if lock != (target_user_id,):
        raise ValueError("Invalid account lock")

    status, deleted_at = one(
        cursor,
        """
        SELECT status,deleted_at
        FROM users
        WHERE id=%s
        FOR UPDATE
        """,
        (target_user_id,),
    )

    if status != "PENDING" or deleted_at is not None:
        raise ValueError("Account is not eligible")

    revision, = one(
        cursor,
        """
        SELECT authorization_revision
        FROM auth_user_revisions
        WHERE user_id=%s
        FOR UPDATE
        """,
        (target_user_id,),
    )

    if not valid_id(revision) or revision == (1 << 64)-1:
        raise ValueError("Invalid authorization revision")

    cursor.execute(
        """
        SELECT r.code
        FROM user_roles ur
        JOIN roles r ON r.id=ur.role_id
        WHERE ur.user_id=%s
        ORDER BY r.code
        FOR SHARE
        """,
        (target_user_id,),
    )

    roles = tuple(row[0] for row in cursor.fetchall())

    if roles != (target_role,):
        raise ValueError("Target role mismatch")

    organization_id, = one(
        cursor,
        """
        SELECT organization_vendor_id
        FROM user_profiles
        WHERE user_id=%s
        FOR UPDATE
        """,
        (target_user_id,),
    )

    worker_id = None
    membership_id = None

    if target_role == "VENDOR":

        vendor_id, business_status, public_id = one(
            cursor,
            """
            SELECT id,status,public_id
            FROM vendors
            WHERE owner_user_id=%s
            FOR UPDATE
            """,
            (target_user_id,),
        )

        if organization_id is not None:
            raise ValueError(
                "Invalid vendor account organization"
            )

        decision = decide_account_approval(
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            actor_status="ACTIVE",
            target_user_id=target_user_id,
            target_role=target_role,
            target_status=status,
            business_status=business_status,
        )

    else:

        (
            worker_id,
            worker_type,
            business_status,
            availability,
            public_id,
        ) = one(
            cursor,
            """
            SELECT id,worker_type,approval_status,
                   availability_status,public_id
            FROM workers
            WHERE user_id=%s
            FOR UPDATE
            """,
            (target_user_id,),
        )

        if worker_type != target_role:
            raise ValueError("Worker type mismatch")

        membership_id, vendor_id, membership = one(
            cursor,
            """
            SELECT id,vendor_id,membership_status
            FROM vendor_workers
            WHERE worker_id=%s
            AND membership_status IN ('PENDING','ACTIVE')
            FOR UPDATE
            """,
            (worker_id,),
        )

        if organization_id != vendor_id:
            raise ValueError(
                "Worker organization mismatch"
            )

        vendor_status, owner_id = one(
            cursor,
            """
            SELECT status,owner_user_id
            FROM vendors
            WHERE id=%s
            FOR UPDATE
            """,
            (vendor_id,),
        )

        verify_locked_vendor_owner(
            cursor,
            vendor_id=vendor_id,
            owner_user_id=owner_id,
        )

        owner_status, owner_deleted = one(
            cursor,
            """
            SELECT status,deleted_at
            FROM users
            WHERE id=%s
            FOR UPDATE
            """,
            (owner_id,),
        )

        if (
            owner_status != "ACTIVE"
            or owner_deleted is not None
        ):
            raise ValueError(
                "Vendor owner is not active"
            )

        decision = decide_account_approval(
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            actor_status="ACTIVE",
            target_user_id=target_user_id,
            target_role=target_role,
            target_status=status,
            business_status=business_status,
            membership_status=membership,
            availability_status=availability,
            vendor_status=vendor_status,
        )

    if not valid_id(vendor_id):
        raise ValueError("Invalid vendor identity")

    if worker_id is not None and not valid_id(worker_id):
        raise ValueError("Invalid worker identity")

    if membership_id is not None and not valid_id(membership_id):
        raise ValueError("Invalid membership identity")

    if type(public_id) is not str or not 1 <= len(public_id) <= 40:
        raise ValueError("Invalid public reference")

    return LockedApprovalTarget(
        user_id=target_user_id,
        role=target_role,
        revision=revision,
        vendor_id=vendor_id,
        worker_id=worker_id,
        membership_id=membership_id,
        public_id=public_id,
        decision=decision,
    )
