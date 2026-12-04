
"""Offline offer evidence verifier.
Requires complete trusted records and UTC transaction timestamps.
Does not independently authorize or assign a task.
"""

from datetime import datetime

class OfferEvidenceDenied(Exception):
    pass

MAX_ID = 2**64 - 1

def require(condition):
    if condition is not True:
        raise OfferEvidenceDenied("Invalid offer evidence")

def valid_id(value):
    return type(value) is int and 0 < value <= MAX_ID

def valid_generation(value):
    return type(value) is int and 0 <= value <= MAX_ID

def valid_time(value):
    return type(value) is datetime and value.tzinfo is None

def next_generation(generations):
    require(type(generations) in (list, tuple))
    require(all(valid_generation(g) for g in generations))
    require(len(set(generations)) == len(generations))

    if not generations:
        return 0

    latest = max(generations)
    require(latest < MAX_ID)
    return latest + 1

def verify_offer(task_id, worker_id, offer_id,
                 requested_generation, task_status,
                 active_assignment, generations, offers, now):

    require(valid_id(task_id))
    require(valid_id(worker_id))
    require(valid_id(offer_id))
    require(valid_generation(requested_generation))
    require(type(active_assignment) is bool)
    require(valid_time(now))
    require(type(generations) in (list, tuple))
    require(type(offers) in (list, tuple))

    generation_map = {}
    opened = []

    for row in generations:
        require(type(row) is dict)
        require(valid_id(row.get("task_id")))
        require(row["task_id"] == task_id)

        number = row.get("offer_generation")
        require(valid_generation(number))
        require(number not in generation_map)

        status = row.get("status")
        require(status in ("OPEN", "CLOSED"))

        created = row.get("created_at")
        require(valid_time(created))
        require(created <= now)
        require("closed_at" in row)

        closed = row["closed_at"]

        if status == "OPEN":
            require(closed is None)
            opened.append(number)
        else:
            require(valid_time(closed))
            require(created <= closed <= now)

        generation_map[number] = row

    require(len(opened) <= 1)

    if opened:
        require(opened[0] == max(generation_map))

    seen_ids = set()
    seen_workers = set()
    selected = None

    for row in offers:
        require(type(row) is dict)

        for field in ("id", "task_id", "driver_worker_id"):
            require(valid_id(row.get(field)))

        require(row["task_id"] == task_id)
        require(row["id"] not in seen_ids)
        seen_ids.add(row["id"])

        number = row.get("offer_generation")
        require(valid_generation(number))
        require(number in generation_map)

        key = (number, row["driver_worker_id"])
        require(key not in seen_workers)
        seen_workers.add(key)

        status = row.get("status")
        require(status in (
            "PENDING", "ACCEPTED", "EXPIRED", "REVOKED"
        ))

        offered = row.get("offered_at")
        require(valid_time(offered))
        require(generation_map[number]["created_at"] <= offered <= now)

        require("expires_at" in row)
        expires = row["expires_at"]

        if expires is not None:
            require(valid_time(expires))
            require(expires > offered)

        require("accepted_at" in row)
        accepted = row["accepted_at"]

        if status == "ACCEPTED":
            require(valid_time(accepted))
            require(offered <= accepted <= now)
            if expires is not None:
                require(accepted < expires)
        else:
            require(accepted is None)

        generation = generation_map[number]

        if generation["status"] == "CLOSED":
            require(status != "PENDING")
            require(offered <= generation["closed_at"])
            if accepted is not None:
                require(accepted <= generation["closed_at"])

        if row["id"] == offer_id:
            selected = row

    current = (
        len(opened) == 1
        and opened[0] == requested_generation
    )

    own_pending = (
        selected is not None
        and selected["driver_worker_id"] == worker_id
        and selected["offer_generation"] == requested_generation
        and selected["status"] == "PENDING"
        and (
            selected["expires_at"] is None
            or now < selected["expires_at"]
        )
        and current
    )

    return {
        "generation_current": current,
        "own_pending_offer": own_pending,
        "claimable_task": (
            task_status == "OFFERED"
            and not active_assignment
            and current
            and own_pending
        ),
    }
