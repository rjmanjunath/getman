import json


def audit_account_creation(
    cursor, actor_id, user_id, role, status
):
    details = json.dumps({
        "role": role,
        "initial_status": status,
        "source": "SUPER_ADMIN_ACCOUNT_MANAGEMENT",
    })

    cursor.execute(
        """
        INSERT INTO audit_events
        (actor_user_id, action, entity_type,
         entity_id, event_details)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            actor_id,
            "ACCOUNT_CREATED",
            "USER",
            user_id,
            details,
        ),
    )

    if cursor.rowcount != 1:
        raise RuntimeError("Audit insertion failed")
