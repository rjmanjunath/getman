"""Super Admin account approval transaction."""

import json

from .account_authorized_read import (
    execute_authorized_read,
)

APPROVAL_ROLES = frozenset({
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})

MAX_ID = (1 << 64) - 1


def validate_target(role, user_id):
    if role not in APPROVAL_ROLES:
        raise ValueError("Unsupported approval role")

    if type(user_id) is not int:
        raise ValueError("Invalid user ID")

    if not 1 <= user_id <= MAX_ID:
        raise ValueError("Invalid user ID")


def one(cursor, sql, params):
    cursor.execute(sql, params)
    rows = cursor.fetchall()

    if len(rows) != 1:
        raise ValueError(
            "Account is not eligible for approval"
        )

    return rows[0]


def update_one(cursor, sql, params):
    cursor.execute(sql, params)

    if cursor.rowcount != 1:
        raise ValueError(
            "Account state changed; refresh monitoring"
        )


def approve_in_transaction(
    cursor,
    actor,
    role,
    user_id,
):
    validate_target(role, user_id)

    if actor.user_id == user_id:
        raise PermissionError(
            "Self approval is prohibited"
        )

    one(
        cursor,
        """
        SELECT user_id
        FROM auth_user_locks
        WHERE user_id = %s
        FOR UPDATE
        """,
        (user_id,),
    )

    status, deleted_at = one(
        cursor,
        """
        SELECT status, deleted_at
        FROM users
        WHERE id = %s
        FOR UPDATE
        """,
        (user_id,),
    )

    if status != "PENDING" or deleted_at is not None:
        raise ValueError(
            "Only pending accounts can be approved"
        )

    revision, = one(
        cursor,
        """
        SELECT authorization_revision
        FROM auth_user_revisions
        WHERE user_id = %s
        FOR UPDATE
        """,
        (user_id,),
    )

    if not 1 <= revision < MAX_ID:
        raise ValueError(
            "Invalid authorization revision"
        )

    cursor.execute(
        """
        SELECT r.code
        FROM user_roles ur
        JOIN roles r ON r.id = ur.role_id
        WHERE ur.user_id = %s
        FOR UPDATE
        """,
        (user_id,),
    )

    roles = tuple(
        row[0] for row in cursor.fetchall()
    )

    if roles != (role,):
        raise ValueError(
            "Target account role mismatch"
        )

    details = {
        "role": role,
        "previous_status": "PENDING",
        "new_status": "ACTIVE",
        "source": "SUPER_ADMIN_ACCOUNT_MANAGEMENT",
    }

    if role == "VENDOR":

        vendor_id, vendor_status = one(
            cursor,
            """
            SELECT id, status
            FROM vendors
            WHERE owner_user_id = %s
            FOR UPDATE
            """,
            (user_id,),
        )

        if vendor_status != "PENDING":
            raise ValueError(
                "Vendor is not pending approval"
            )

        update_one(
            cursor,
            """
            UPDATE vendors
            SET status = 'APPROVED'
            WHERE id = %s
              AND status = 'PENDING'
            """,
            (vendor_id,),
        )

        details["vendor_id"] = str(vendor_id)

    else:

        worker_id, worker_type, approval, availability = one(
            cursor,
            """
            SELECT id, worker_type,
                   approval_status,
                   availability_status
            FROM workers
            WHERE user_id = %s
            FOR UPDATE
            """,
            (user_id,),
        )

        if (
            worker_type != role
            or approval != "PENDING"
            or availability != "OFFLINE"
        ):
            raise ValueError(
                "Worker is not eligible for approval"
            )

        membership_id, vendor_id, membership = one(
            cursor,
            """
            SELECT id, vendor_id, membership_status
            FROM vendor_workers
            WHERE worker_id = %s
              AND membership_status IN (
                  'PENDING', 'ACTIVE'
              )
            FOR UPDATE
            """,
            (worker_id,),
        )

        if membership != "PENDING":
            raise ValueError(
                "Worker membership is not pending"
            )

        vendor_status, = one(
            cursor,
            """
            SELECT status
            FROM vendors
            WHERE id = %s
            FOR UPDATE
            """,
            (vendor_id,),
        )

        if vendor_status != "APPROVED":
            raise ValueError(
                "Approved vendor is required"
            )

        update_one(
            cursor,
            """
            UPDATE workers
            SET approval_status = 'APPROVED'
            WHERE id = %s
              AND approval_status = 'PENDING'
              AND availability_status = 'OFFLINE'
            """,
            (worker_id,),
        )

        update_one(
            cursor,
            """
            UPDATE vendor_workers
            SET membership_status = 'ACTIVE'
            WHERE id = %s
              AND membership_status = 'PENDING'
            """,
            (membership_id,),
        )

        details["worker_id"] = str(worker_id)
        details["vendor_id"] = str(vendor_id)

    update_one(
        cursor,
        """
        UPDATE users
        SET status = 'ACTIVE',
            updated_at = UTC_TIMESTAMP(6)
        WHERE id = %s
          AND status = 'PENDING'
          AND deleted_at IS NULL
        """,
        (user_id,),
    )

    update_one(
        cursor,
        """
        UPDATE auth_user_revisions
        SET authorization_revision =
            authorization_revision + 1
        WHERE user_id = %s
          AND authorization_revision = %s
        """,
        (user_id, revision),
    )

    cursor.execute(
        """
        UPDATE auth_sessions
        SET revoked_at = UTC_TIMESTAMP(6)
        WHERE user_id = %s
          AND revoked_at IS NULL
        """,
        (user_id,),
    )

    update_one(
        cursor,
        """
        INSERT INTO audit_events (
            actor_user_id,
            action,
            entity_type,
            entity_id,
            event_details,
            created_at
        )
        VALUES (
            %s, %s, 'USER', %s,
            %s, UTC_TIMESTAMP(6)
        )
        """,
        (
            actor.user_id,
            "ACCOUNT_APPROVED",
            user_id,
            json.dumps(details),
        ),
    )

    return {
        "user_id": str(user_id),
        "role": role,
        "status": "ACTIVE",
    }


def approve_authorized_account(
    connection_factory,
    verified_claims,
    source_authorizer,
    role,
    user_id,
):
    validate_target(role, user_id)

    def operation(cursor, actor):
        return approve_in_transaction(
            cursor,
            actor,
            role,
            user_id,
        )

    return execute_authorized_read(
        connection_factory,
        verified_claims,
        source_authorizer,
        operation,
    )
