# GETMAN reassignment evidence V2 candidate.
# Confirmed Option B: personal authorization expiry only.
# Offline development. Production deployment not authorized.

"""Offline reassignment authorization evidence.

Requires complete trusted transaction-scoped records.
Historical authority requires independent audit verification.
Does not create grants, offers or assignments.
"""

from datetime import datetime

class ReassignmentEvidenceDenied(Exception):
    pass

def require(condition):
    if condition is not True:
        raise ReassignmentEvidenceDenied(
            "Invalid reassignment evidence"
        )

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def valid_generation(value):
    return type(value) is int and 0 <= value < 2**64

def valid_time(value):
    return type(value) is datetime and value.tzinfo is None

def valid_request(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 128
        and all(33 <= ord(c) <= 126 for c in value)
    )

def valid_fingerprint(value):
    return (
        type(value) is str
        and len(value) == 64
        and all(c in "0123456789abcdef" for c in value)
    )


def verify_generations(task_id, generations, now):
    require(valid_id(task_id))
    require(valid_time(now))
    require(type(generations) in (list, tuple))

    generation_map = {}
    opened = []

    for row in generations:
        require(type(row) is dict)
        require(valid_id(row.get("task_id")))
        require(row["task_id"] == task_id)

        number = row.get("offer_generation")
        require(valid_generation(number))
        require(number not in generation_map)

        created = row.get("created_at")
        require(valid_time(created))
        require(created <= now)
        require("closed_at" in row)

        status = row.get("status")
        require(status in ("OPEN", "CLOSED"))

        if status == "OPEN":
            require(row["closed_at"] is None)
            opened.append(number)
        else:
            require(valid_time(row["closed_at"]))
            require(created <= row["closed_at"] <= now)

        generation_map[number] = row

    require(len(opened) <= 1)

    ordered = sorted(generation_map)
    require(ordered == list(range(len(ordered))))

    for old, new in zip(ordered, ordered[1:]):
        previous = generation_map[old]
        current = generation_map[new]

        require(previous["status"] == "CLOSED")
        require(
            previous["closed_at"] <= current["created_at"]
        )

    if opened:
        require(opened[0] == max(generation_map))

    return generation_map, opened


def verify_cancellation_links(
    task_id, vendor_id, driver_id,
    cancellations, assignments, verify_history, now
):
    for value in (task_id, vendor_id, driver_id):
        require(valid_id(value))

    require(valid_time(now))
    require(type(cancellations) in (list, tuple))
    require(type(assignments) in (list, tuple))
    require(callable(verify_history))

    require(verify_history(
        task_id, vendor_id, cancellations,
        assignments, now
    ) is True)

    assignment_map = {}

    for row in assignments:
        require(type(row) is dict)

        for field in ("id", "task_id", "worker_id"):
            require(valid_id(row.get(field)))

        require(row["task_id"] == task_id)
        require(row["id"] not in assignment_map)
        assignment_map[row["id"]] = row

    cancellation_map = {}
    used_assignments = set()

    for row in cancellations:
        require(type(row) is dict)

        for field in (
            "id", "task_id", "vendor_id",
            "driver_worker_id", "assignment_id"
        ):
            require(valid_id(row.get(field)))

        require(row["task_id"] == task_id)
        require(row["vendor_id"] == vendor_id)
        require(row["id"] not in cancellation_map)

        cancelled = row.get("cancelled_at")
        require(valid_time(cancelled))
        require(cancelled <= now)

        aid = row["assignment_id"]
        require(aid in assignment_map)
        require(aid not in used_assignments)

        assignment = assignment_map[aid]

        require(assignment["worker_id"] ==
                row["driver_worker_id"])
        require(assignment.get("status") == "REVOKED")
        require(assignment.get("assignment_method")
                == "DRIVER_ACCEPTANCE")
        require(assignment.get("ended_at") == cancelled)

        used_assignments.add(aid)
        cancellation_map[row["id"]] = row

    history = sorted(
        cancellation_map.values(),
        key=lambda row: row["cancelled_at"]
    )

    require(len({
        row["cancelled_at"] for row in history
    }) == len(history))

    personal = [
        row for row in history
        if row["driver_worker_id"] == driver_id
    ]

    return cancellation_map, assignment_map, history, personal


def verify_grant_identity(
    row, task_id, vendor_id,
    generation_map, cancellation_map,
    history, verify_authority, now
):
    require(type(row) is dict)

    for field in (
        "id", "task_id", "vendor_id",
        "driver_worker_id", "cancellation_id",
        "authorized_by_user_id"
    ):
        require(valid_id(row.get(field)))

    require(row["task_id"] == task_id)
    require(row["vendor_id"] == vendor_id)

    role = row.get("authorized_by_role")
    require(role in ("ADMIN", "VENDOR"))

    require(valid_request(row.get("request_id")))
    require(valid_fingerprint(
        row.get("request_fingerprint")
    ))

    reason = row.get("reason")
    require(
        type(reason) is str
        and 1 <= len(reason) <= 1000
        and bool(reason.strip())
    )

    number = row.get("offer_generation")
    require(valid_generation(number))
    require(number > 0)
    require(number in generation_map)

    cid = row["cancellation_id"]
    require(cid in cancellation_map)

    cancellation = cancellation_map[cid]

    require(cancellation["driver_worker_id"]
            == row["driver_worker_id"])

    authorized = row.get("authorized_at")
    expires = row.get("expires_at")

    require(valid_time(authorized))
    require(valid_time(expires))
    require(
        cancellation["cancelled_at"] <= authorized <= now
    )
    require(expires > authorized)

    require(
        generation_map[number]["created_at"] == authorized
    )

    applicable = [
        item for item in history
        if item["driver_worker_id"] == row["driver_worker_id"]
        and item["cancelled_at"] <= authorized
    ]

    require(bool(applicable))
    require(applicable[-1]["id"] == cid)

    require(callable(verify_authority))

    require(verify_authority(
        row["id"],
        row["authorized_by_user_id"],
        role,
        vendor_id,
        authorized
    ) is True)

    return cancellation


def verify_grant_lifecycle(
    row, cancellation, generation_map,
    assignment_map, now
):
    status = row.get("status")

    require(status in (
        "ACTIVE", "CONSUMED", "REVOKED",
        "SUPERSEDED", "EXPIRED"
    ))

    require("closed_at" in row)
    require("consumed_assignment_id" in row)

    closed = row["closed_at"]
    consumed = row["consumed_assignment_id"]
    authorized = row["authorized_at"]
    expires = row["expires_at"]

    generation = generation_map[row["offer_generation"]]

    if status == "ACTIVE":
        require(closed is None)
        require(generation["status"] == "OPEN")
    else:
        require(valid_time(closed))
        require(authorized <= closed <= now)

    if status == "EXPIRED":
        require(closed >= expires)

    if status == "CONSUMED":
        require(valid_id(consumed))
        require(consumed in assignment_map)
        require(consumed != cancellation["assignment_id"])
        require(closed < expires)

        assignment = assignment_map[consumed]

        require(assignment["worker_id"]
                == row["driver_worker_id"])

        require(assignment.get("assignment_method")
                == "DRIVER_ACCEPTANCE")

        require(valid_time(assignment.get("assigned_at")))
        require(
            authorized <= assignment["assigned_at"] == closed
        )

        require(generation["status"] == "CLOSED")
        require(generation["closed_at"] == closed)

    else:
        require(consumed is None)

    return status, consumed


def verify_authorizations(
    task_id, vendor_id, generation,
    authorizations, generation_map,
    cancellation_map, assignment_map,
    history, verify_authority, now
):
    require(type(authorizations) in (list, tuple))
    require(callable(verify_authority))

    seen_ids = set()
    seen_requests = set()
    seen_generations = set()
    seen_consumed = set()

    active = []
    current_grant = None

    for row in authorizations:
        cancellation = verify_grant_identity(
            row, task_id, vendor_id,
            generation_map, cancellation_map,
            history, verify_authority, now
        )

        status, consumed = verify_grant_lifecycle(
            row, cancellation, generation_map,
            assignment_map, now
        )

        aid = row["id"]
        number = row["offer_generation"]

        request = (
            row["authorized_by_user_id"],
            row["request_id"]
        )

        require(aid not in seen_ids)
        require(request not in seen_requests)
        require(number not in seen_generations)

        seen_ids.add(aid)
        seen_requests.add(request)
        seen_generations.add(number)

        if consumed is not None:
            require(consumed not in seen_consumed)
            seen_consumed.add(consumed)

        if status == "ACTIVE":
            active.append(row)

        if number == generation:
            current_grant = row

    require(len(active) <= 1)

    return current_grant


def verify_reassignment(
    task_id, vendor_id, driver_id,
    generation, generations, cancellations,
    authorizations, assignments,
    verify_history, verify_authority, now
):
    require(valid_generation(generation))

    generation_map, opened = verify_generations(
        task_id, generations, now
    )

    cancellation_map, assignment_map, history, personal = (
        verify_cancellation_links(
            task_id, vendor_id, driver_id,
            cancellations, assignments, verify_history, now
        )
    )

    grant = verify_authorizations(
        task_id, vendor_id, generation,
        authorizations, generation_map,
        cancellation_map, assignment_map,
        history, verify_authority, now
    )

    current = opened == [generation]

    latest = history[-1] if history else None
    latest_personal = personal[-1] if personal else None

    if latest is None:
        require(not authorizations)

    renewal = (
        latest is not None
        and current
        and grant is not None
        and grant["authorized_at"] >= latest["cancelled_at"]
        and grant["status"] in ("ACTIVE", "EXPIRED")
    )

    # Option B: personal expiry does not invalidate
    # otherwise valid offers for other eligible drivers.
    personal_valid = (
        renewal
        and grant["status"] == "ACTIVE"
        and now < grant["expires_at"]
        and latest_personal is not None
        and grant["driver_worker_id"] == driver_id
        and grant["cancellation_id"] == latest_personal["id"]
    )

    satisfied = (
        current if latest is None
        else renewal and (
            latest_personal is None or personal_valid
        )
    )

    return {
        "generation_current": current,
        "renewal_verified": renewal,
        "personal_authorization_required": bool(personal),
        "personal_authorization_valid": personal_valid,
        "reassignment_policy_satisfied": satisfied,
        "authorization_id": (
            grant["id"] if personal_valid else None
        )
    }
