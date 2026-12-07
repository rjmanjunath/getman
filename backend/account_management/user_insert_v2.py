"""Insert a user according to the authorized creation plan."""

from .account_creation_plan_v2 import (
    AccountCreationPlan,
)

from .organization_policy_v2 import valid_id


def insert_planned_user(
    cursor,
    *,
    plan,
    data,
    password_hash,
):

    if type(plan) is not AccountCreationPlan:
        raise PermissionError(
            "Authorized creation plan required"
        )

    if type(data) is not dict:
        raise ValueError("Invalid account data")

    if plan.target_role != plan.decision.target_role:
        raise PermissionError(
            "Account creation plan mismatch"
        )

    status = plan.decision.user_status

    if status not in ("ACTIVE", "PENDING"):
        raise PermissionError(
            "Invalid initial account status"
        )

    if (
        type(password_hash) is not str
        or not 1 <= len(password_hash) <= 255
        or not password_hash.startswith(
            ("$2a$", "$2b$", "$2y$")
        )
    ):
        raise ValueError("Invalid password hash")

    cursor.execute(
        """
        INSERT INTO users (
            username,
            email,
            password_hash,
            full_name,
            phone,
            status
        )
        VALUES (%s,%s,%s,%s,%s,%s)
        """,
        (
            data["username"],
            data["email"],
            password_hash,
            data["full_name"],
            data["phone"],
            status,
        ),
    )

    if cursor.rowcount != 1:
        raise RuntimeError(
            "User insertion failed"
        )

    user_id = cursor.lastrowid

    if not valid_id(user_id):
        raise RuntimeError(
            "Invalid inserted user identity"
        )

    return user_id
