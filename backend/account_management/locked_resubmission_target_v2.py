"""Load rejected accounts under transaction locks."""

from dataclasses import dataclass

from .vendor_owner_guard_v2 import (
    verify_locked_vendor_owner,
)

from .account_approval_policy_v2 import valid_id

from .account_lock_order_v2 import lock_account_identities

from .account_response_v2 import reference_identifier


@dataclass(frozen=True)
class LockedResubmissionTarget:

    user_id: int
    role: str
    revision: int
    vendor_id: int
    worker_id: int | None
    membership_id: int | None
    public_id: str
    actor_user_id: int
    actor_role: str
    actor_vendor_id: int | None
    vendor_status: str | None


def one(cursor,sql,params):

    cursor.execute(sql,params)

    rows = cursor.fetchall()

    if len(rows) != 1:

        raise ValueError(
            "Resubmission record unavailable or ambiguous"
        )

    return rows[0]


def require_role(cursor,uid,role):

    cursor.execute(
        """
        SELECT r.code
        FROM user_roles ur
        JOIN roles r ON r.id=ur.role_id
        WHERE ur.user_id=%s
        ORDER BY r.code
        FOR SHARE
        """,
        (uid,),
    )

    roles = tuple(row[0] for row in cursor.fetchall())

    if roles != (role,):

        raise PermissionError("Account role mismatch")


def load_locked_resubmission_target(
    cursor,
    *,
    actor_user_id,
    actor_role,
    target_user_id,
    target_role,
):

    if not all(valid_id(uid) for uid in (
        actor_user_id,target_user_id
    )):

        raise ValueError("Invalid account identity")

    if actor_user_id == target_user_id:

        raise PermissionError("Self-resubmission denied")

    if target_role not in (
        "VENDOR","DRIVER","TECHNICIAN"
    ):

        raise ValueError("Unsupported target role")

    expected_actor = (
        "SUBADMIN"
        if target_role == "VENDOR"
        else "VENDOR"
    )

    if actor_role != expected_actor:

        raise PermissionError("Unauthorized creator role")

    lock_account_identities(
        cursor,actor_user_id,target_user_id
    )

    actor_status,actor_deleted = one(
        cursor,
        """
        SELECT status,deleted_at
        FROM users
        WHERE id=%s FOR UPDATE
        """,
        (actor_user_id,),
    )

    if actor_status != "ACTIVE" or actor_deleted is not None:

        raise PermissionError("Active creator required")

    require_role(cursor,actor_user_id,actor_role)

    status,deleted_at = one(
        cursor,
        """
        SELECT status,deleted_at
        FROM users
        WHERE id=%s FOR UPDATE
        """,
        (target_user_id,),
    )

    if status != "DISABLED" or deleted_at is not None:

        raise ValueError("Rejected account required")

    require_role(cursor,target_user_id,target_role)

    revision, = one(
        cursor,
        """
        SELECT authorization_revision
        FROM auth_user_revisions
        WHERE user_id=%s FOR UPDATE
        """,
        (target_user_id,),
    )

    if not valid_id(revision) or revision == 2**64-1:

        raise ValueError("Invalid authorization revision")

    organization_id, = one(
        cursor,
        """
        SELECT organization_vendor_id
        FROM user_profiles
        WHERE user_id=%s FOR UPDATE
        """,
        (target_user_id,),
    )

    worker_id = None
    membership_id = None
    actor_vendor_id = None
    vendor_status = None

    if target_role == "VENDOR":

        vendor_id,business_status,public_id = one(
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

            raise ValueError("Invalid vendor organization")

        if business_status != "REJECTED":

            raise ValueError("Rejected vendor required")

    else:

        actor_vendor_id,vendor_status = one(
            cursor,
            """
            SELECT id,status
            FROM vendors
            WHERE owner_user_id=%s
            FOR UPDATE
            """,
            (actor_user_id,),
        )

        verify_locked_vendor_owner(
            cursor,
            vendor_id=actor_vendor_id,
            owner_user_id=actor_user_id,
        )

        if vendor_status != "APPROVED":

            raise PermissionError("Approved vendor required")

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

            raise ValueError("Worker role mismatch")

        if business_status != "REJECTED":

            raise ValueError("Rejected worker required")

        if availability != "OFFLINE":

            raise ValueError("Worker must remain offline")

        membership_id,vendor_id,membership = one(
            cursor,
            """
            SELECT id,vendor_id,membership_status
            FROM vendor_workers
            WHERE worker_id=%s
            AND membership_status <> 'REMOVED'
            FOR UPDATE
            """,
            (worker_id,),
        )

        if membership != "INACTIVE":

            raise ValueError("Inactive membership required")

        if not (
            vendor_id == actor_vendor_id
            and organization_id == vendor_id
        ):

            raise PermissionError("Cross-vendor access denied")

    if not valid_id(vendor_id):

        raise ValueError("Invalid vendor identity")

    if worker_id is not None and not valid_id(worker_id):

        raise ValueError("Invalid worker identity")

    if membership_id is not None and not valid_id(membership_id):

        raise ValueError("Invalid membership identity")

    reference_identifier(public_id,target_role)

    return LockedResubmissionTarget(
        user_id=target_user_id,
        role=target_role,
        revision=revision,
        vendor_id=vendor_id,
        worker_id=worker_id,
        membership_id=membership_id,
        public_id=public_id,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        actor_vendor_id=actor_vendor_id,
        vendor_status=vendor_status,
    )
