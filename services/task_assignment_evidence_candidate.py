
"""Offline assignment evidence verifier.
Requires complete, trusted, transaction-scoped assignment records.
Does not modify tasks or authorize operations independently.
"""

class AssignmentEvidenceDenied(Exception):
    pass

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def require(condition):
    if condition is not True:
        raise AssignmentEvidenceDenied("Invalid assignment evidence")

def verify_assignments(task_id, worker_id, task_type, assignments):
    require(valid_id(task_id))
    require(valid_id(worker_id))
    require(type(task_type) is str)
    require(task_type in ("GAS_FILLING", "SERVICE"))
    require(type(assignments) in (list, tuple))

    expected_method = {
        "GAS_FILLING": "DRIVER_ACCEPTANCE",
        "SERVICE": "VENDOR_TECHNICIAN_ASSIGNMENT"
    }[task_type]

    seen = set()
    active = []

    for row in assignments:
        require(type(row) is dict)

        for field in ("id", "task_id", "worker_id"):
            require(valid_id(row.get(field)))

        require(row["task_id"] == task_id)
        require(row["id"] not in seen)
        seen.add(row["id"])

        require(row.get("assignment_method") == expected_method)

        status = row.get("status")
        require(type(status) is str)
        require(status in ("ACTIVE", "REVOKED", "COMPLETED"))
        require("ended_at" in row)

        if status == "ACTIVE":
            require(row["ended_at"] is None)
            active.append(row)
        else:
            require(row["ended_at"] is not None)

    require(len(active) <= 1)

    current = active[0] if active else None

    return {
        "active_assignment": current is not None,
        "own_assignment": (
            current is not None
            and current["worker_id"] == worker_id
        ),
        "unassigned_task": current is None,
        "active_assignment_id": (
            current["id"] if current is not None else None
        ),
        "active_worker_id": (
            current["worker_id"] if current is not None else None
        ),
    }
