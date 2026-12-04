
"""Offline worker identity and membership evidence.
Records must originate from trusted server-side repositories.
"""

class WorkerIdentityDenied(Exception):
    pass

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def require(condition):
    if condition is not True:
        raise WorkerIdentityDenied("Invalid worker authority")

def verify_vendor_owner(actor_user_id, vendor_id, vendor):
    require(valid_id(actor_user_id))
    require(valid_id(vendor_id))
    require(type(vendor) is dict)
    require(valid_id(vendor.get("id")))
    require(valid_id(vendor.get("owner_user_id")))
    require(vendor["id"] == vendor_id)
    return vendor["owner_user_id"] == actor_user_id

def verify_worker(worker_id, vendor_id, expected_type,
                  worker, account, membership):

    require(valid_id(worker_id))
    require(valid_id(vendor_id))
    require(type(expected_type) is str)
    require(expected_type in ("DRIVER", "TECHNICIAN"))

    for record, fields in (
        (worker, ("id", "user_id")),
        (account, ("id",)),
        (membership, ("id", "worker_id", "vendor_id")),
    ):
        require(type(record) is dict)
        for field in fields:
            require(valid_id(record.get(field)))

    require(worker["id"] == worker_id)
    require(worker["user_id"] == account["id"])
    require(membership["worker_id"] == worker_id)
    require(membership["vendor_id"] == vendor_id)
    require(worker.get("worker_type") == expected_type)

    account_active = (
        account.get("status") == "ACTIVE"
        and account.get("roles") == (expected_type,)
    )

    active_membership = membership.get("status") == "ACTIVE"
    approved = worker.get("approval_status") == "APPROVED"
    availability = worker.get("availability_status")

    eligible = (
        account_active and approved and active_membership
        and availability in ("AVAILABLE", "OFFLINE", "BUSY")
    )

    return {
        "worker_id": worker_id,
        "user_id": worker["user_id"],
        "winning_vendor_membership": active_membership,
        "worker_eligible": eligible and availability == "AVAILABLE",
        "target_driver_eligible": (
            expected_type == "DRIVER" and eligible
        ),
        "target_technician_eligible": (
            expected_type == "TECHNICIAN"
            and eligible and availability == "AVAILABLE"
        ),
    }

def verify_actor_worker(actor_user_id, actor_role, worker):
    require(valid_id(actor_user_id))
    require(type(actor_role) is str)
    require(actor_role in ("DRIVER", "TECHNICIAN"))
    require(type(worker) is dict)
    require(valid_id(worker.get("id")))
    require(valid_id(worker.get("user_id")))
    return (
        worker["user_id"] == actor_user_id
        and worker.get("worker_type") == actor_role
    )
