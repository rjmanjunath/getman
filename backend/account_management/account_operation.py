from .account_creation_policy_final import creation_plan
from .account_insert import insert_user, insert_role
from .account_security_insert import initialize_account_security
from .vendor_insert import insert_vendor
from .worker_insert import insert_worker
from .account_audit import audit_account_creation


def create_account_in_transaction(
    cursor, verified_actor, role, data, password_hash
):
    plan = creation_plan(verified_actor, role)
    status = plan["user_status"]

    user_id = insert_user(
        cursor, data, password_hash, status
    )

    insert_role(cursor, user_id, role)
    initialize_account_security(cursor, user_id)

    result = {
        "user_id": user_id,
        "role": role,
        "status": status,
    }

    if role == "VENDOR":
        result["vendor_id"] = insert_vendor(
            cursor, user_id, data
        )

    if role in ("DRIVER", "TECHNICIAN"):
        result["worker_id"] = insert_worker(
            cursor, user_id, role, data["vendor_id"]
        )

    audit_account_creation(
        cursor, verified_actor.user_id,
        user_id, role, status
    )

    return result
