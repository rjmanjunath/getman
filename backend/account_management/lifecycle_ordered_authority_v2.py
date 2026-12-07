"""Transaction-wide ordered lifecycle authorization."""

from .lifecycle_lock_plan_v2 import (
    build_lifecycle_lock_plan,
    acquire_lifecycle_locks,
    revalidate_lifecycle_lock_plan,
    valid_id,
    TARGET_ROLES,
)


def build_ordered_lifecycle_authorizer(
    *,
    authorize,
    actor_user_id,
    target_user_id,
    target_role,
):

    if not callable(authorize):
        raise TypeError("Authorization callback required")

    if not all(valid_id(uid) for uid in (
        actor_user_id,target_user_id
    )):
        raise ValueError("Invalid account identity")

    if actor_user_id == target_user_id:
        raise PermissionError("Self operation denied")

    if (
        type(target_role) is not str
        or target_role not in TARGET_ROLES
    ):
        raise ValueError("Invalid target role")

    def ordered_authorize(conn):

        if conn.in_transaction is not True:
            raise RuntimeError("Active transaction required")

        with conn.cursor() as cur:

            try:

                plan = build_lifecycle_lock_plan(
                    cur,
                    actor_user_id=actor_user_id,
                    target_user_id=target_user_id,
                    target_role=target_role,
                )

                acquire_lifecycle_locks(cur,plan)

            except (ValueError, PermissionError):

                raise PermissionError(
                    "Account operation not authorized"
                ) from None

        actor = authorize(conn)

        if (
            type(actor) is not int
            or actor != actor_user_id
        ):
            raise PermissionError(
                "Authorization identity mismatch"
            )

        if conn.in_transaction is not True:
            raise RuntimeError("Transaction lost")

        with conn.cursor() as cur:

            revalidate_lifecycle_lock_plan(
                cur,plan
            )

        if conn.in_transaction is not True:
            raise RuntimeError("Transaction lost")

        return actor

    return ordered_authorize
