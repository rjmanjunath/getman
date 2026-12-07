"""Initialize security records for a newly created account."""

from .creation_policy_v2 import ACCOUNT_ROLES
from .organization_policy_v2 import valid_id


def require_one(cursor):

    if cursor.rowcount != 1:
        raise RuntimeError(
            "Security record insertion failed"
        )


def insert_account_security(
    cursor,
    *,
    user_id,
    role,
):

    if not valid_id(user_id):
        raise ValueError("Invalid user identity")

    if type(role) is not str or role not in ACCOUNT_ROLES:
        raise ValueError("Invalid account role")

    cursor.execute(
        """
        SELECT id
        FROM roles
        WHERE code=%s
        """,
        (role,),
    )

    rows = cursor.fetchall()

    if len(rows) != 1:
        raise RuntimeError(
            "Account role unavailable"
        )

    row = rows[0]

    if isinstance(row,dict):
        role_id = row.get("id")

    elif isinstance(row,(tuple,list)) and len(row) == 1:
        role_id = row[0]

    else:
        role_id = None

    if not valid_id(role_id):
        raise RuntimeError(
            "Invalid role identity"
        )

    cursor.execute(
        """
        INSERT INTO user_roles (
            user_id,
            role_id
        )
        VALUES (%s,%s)
        """,
        (user_id,role_id),
    )

    require_one(cursor)

    cursor.execute(
        """
        INSERT INTO auth_user_locks (
            user_id
        )
        VALUES (%s)
        """,
        (user_id,),
    )

    require_one(cursor)

    cursor.execute(
        """
        INSERT INTO auth_user_revisions (
            user_id,
            authorization_revision
        )
        VALUES (%s,1)
        """,
        (user_id,),
    )

    require_one(cursor)
