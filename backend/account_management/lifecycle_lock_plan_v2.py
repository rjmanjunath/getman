"""Deterministic transaction-wide lifecycle account locking."""

from dataclasses import dataclass

from .account_lock_order_v2 import (
    lock_account_identities,
)

MAX_ID = 2**64 - 1

TARGET_ROLES = frozenset({
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})


def valid_id(value):

    return (
        type(value) is int
        and 1 <= value <= MAX_ID
    )


@dataclass(frozen=True)
class LifecycleLockPlan:

    actor_user_id: int
    target_user_id: int
    target_role: str
    vendor_owner_user_id: int | None = None
    vendor_id: int | None = None

    @property
    def account_ids(self):

        identities = {
            self.actor_user_id,
            self.target_user_id,
        }

        if self.vendor_owner_user_id is not None:

            identities.add(
                self.vendor_owner_user_id
            )

        return tuple(sorted(identities))


def build_lifecycle_lock_plan(
    cursor,
    *,
    actor_user_id,
    target_user_id,
    target_role,
):

    if not all(valid_id(uid) for uid in (
        actor_user_id,target_user_id
    )):

        raise ValueError("Invalid account identity")

    if actor_user_id == target_user_id:

        raise PermissionError(
            "Self lifecycle operation denied"
        )

    if (
        type(target_role) is not str
        or target_role not in TARGET_ROLES
    ):

        raise ValueError("Invalid lifecycle target role")

    if target_role == "VENDOR":

        return LifecycleLockPlan(
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            target_role=target_role,
        )

    # Non-locking relationship discovery.
    # These values are hints, not authorization decisions.

    cursor.execute("""
        SELECT v.id,v.owner_user_id
        FROM workers w
        JOIN vendor_workers vw
          ON vw.worker_id=w.id
        JOIN vendors v
          ON v.id=vw.vendor_id
        WHERE w.user_id=%s
          AND w.worker_type=%s
          AND vw.membership_status<>'REMOVED'
    """,(target_user_id,target_role))

    rows = cursor.fetchall()

    if len(rows) != 1:

        raise ValueError(
            "Unique worker relationship required"
        )

    vendor_id,owner_id = rows[0]

    if not all(valid_id(uid) for uid in (
        vendor_id,owner_id
    )):

        raise ValueError(
            "Invalid worker organization identity"
        )

    if owner_id == target_user_id:

        raise ValueError(
            "Invalid worker ownership"
        )

    return LifecycleLockPlan(
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        target_role=target_role,
        vendor_owner_user_id=owner_id,
        vendor_id=vendor_id,
    )


def acquire_lifecycle_locks(cursor,plan):

    if type(plan) is not LifecycleLockPlan:

        raise TypeError("Lifecycle lock plan required")

    if not all(valid_id(uid) for uid in plan.account_ids):

        raise ValueError("Invalid lock identity")

    lock_account_identities(
        cursor,*plan.account_ids
    )


def revalidate_lifecycle_lock_plan(cursor,plan):

    if type(plan) is not LifecycleLockPlan:
        raise TypeError("Lifecycle lock plan required")

    if plan.target_role == "VENDOR":

        current = build_lifecycle_lock_plan(
            cursor,
            actor_user_id=plan.actor_user_id,
            target_user_id=plan.target_user_id,
            target_role=plan.target_role,
        )

        if current != plan:
            raise PermissionError(
                "Account operation not authorized"
            )

        return current

    cursor.execute("""
        SELECT id,worker_type
        FROM workers
        WHERE user_id=%s
        FOR UPDATE
    """,(plan.target_user_id,))

    rows = cursor.fetchall()

    if len(rows) != 1:
        raise PermissionError(
            "Account operation not authorized"
        )

    worker_id,worker_type = rows[0]

    if (
        not valid_id(worker_id)
        or worker_type != plan.target_role
    ):
        raise PermissionError(
            "Account operation not authorized"
        )

    cursor.execute("""
        SELECT vendor_id
        FROM vendor_workers
        WHERE worker_id=%s
        AND membership_status<>'REMOVED'
        FOR UPDATE
    """,(worker_id,))

    if tuple(cursor.fetchall()) != (
        (plan.vendor_id,),
    ):
        raise PermissionError(
            "Account operation not authorized"
        )

    cursor.execute("""
        SELECT owner_user_id
        FROM vendors
        WHERE id=%s
        FOR UPDATE
    """,(plan.vendor_id,))

    if tuple(cursor.fetchall()) != (
        (plan.vendor_owner_user_id,),
    ):
        raise PermissionError(
            "Account operation not authorized"
        )

    return plan
