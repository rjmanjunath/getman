"""Transactional vendor-owner authorization guard."""

MAX_ID = (1 << 64) - 1


def valid_id(value):

    return (
        type(value) is int
        and 0 < value <= MAX_ID
    )


def deny():

    raise PermissionError(
        "Account operation not authorized"
    )


def verify_locked_vendor_owner(
    cursor,
    *,
    vendor_id,
    owner_user_id,
):

    if not valid_id(vendor_id):
        deny()

    if not valid_id(owner_user_id):
        deny()

    cursor.execute(
        """
        SELECT user_id
        FROM auth_user_locks
        WHERE user_id=%s
        FOR UPDATE
        """,
        (owner_user_id,),
    )

    if tuple(cursor.fetchall()) != (
        (owner_user_id,),
    ):
        deny()

    cursor.execute(
        """
        SELECT id,status,deleted_at
        FROM users
        WHERE id=%s
        FOR UPDATE
        """,
        (owner_user_id,),
    )

    if tuple(cursor.fetchall()) != (
        (owner_user_id,"ACTIVE",None),
    ):
        deny()

    cursor.execute(
        """
        SELECT r.code
        FROM user_roles ur
        JOIN roles r
          ON r.id=ur.role_id
        WHERE ur.user_id=%s
        ORDER BY r.code
        FOR SHARE
        """,
        (owner_user_id,),
    )

    if tuple(cursor.fetchall()) != (
        ("VENDOR",),
    ):
        deny()

    cursor.execute(
        """
        SELECT id,owner_user_id,status
        FROM vendors
        WHERE id=%s
        FOR UPDATE
        """,
        (vendor_id,),
    )

    if tuple(cursor.fetchall()) != (
        (
            vendor_id,
            owner_user_id,
            "APPROVED",
        ),
    ):
        deny()

    return owner_user_id
