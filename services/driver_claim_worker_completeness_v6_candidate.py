"""Offline historical worker completeness verifier.

Requires complete transaction-owned history.
Does not acquire locks or establish database provenance.
Historical workers need not remain approved or available.
"""

class WorkerCompletenessDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise WorkerCompletenessDenied(
            "Incomplete historical worker evidence"
        )

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def required_worker_ids(task_id, driver_id, assignments,
                        cancellations, authorizations, offers):

    require(valid_id(task_id))
    require(valid_id(driver_id))

    required = {driver_id}

    for records, field in (
        (assignments, "worker_id"),
        (cancellations, "driver_worker_id"),
        (authorizations, "driver_worker_id"),
        (offers, "driver_worker_id"),
    ):
        require(type(records) in (list, tuple))
        seen = set()

        for row in records:
            require(type(row) is dict)
            require(valid_id(row.get("id")))
            require(row["id"] not in seen)
            seen.add(row["id"])

            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)
            require(valid_id(row.get(field)))

            required.add(row[field])

    return tuple(sorted(required))

def verify_worker_completeness(task_id, driver_id,
                               workers, assignments,
                               cancellations,
                               authorizations, offers):

    required = required_worker_ids(
        task_id, driver_id, assignments,
        cancellations, authorizations, offers
    )

    require(type(workers) in (list, tuple))

    actual = set()
    users = set()

    for worker in workers:
        require(type(worker) is dict)
        require(valid_id(worker.get("id")))
        require(valid_id(worker.get("user_id")))
        require(worker["id"] not in actual)
        require(worker["user_id"] not in users)
        require(worker.get("worker_type") == "DRIVER")

        actual.add(worker["id"])
        users.add(worker["user_id"])

    require(actual == set(required))

    return required
