
"""Offline cancellation history evidence.
Requires complete trusted records from the same transaction.
Does not independently authorize cancellation or reassignment.
"""

from datetime import datetime

CANCELLATION_EVENT = "DRIVER_ASSIGNMENT_CANCELLED"

class CancellationEvidenceDenied(Exception):
    pass

def require(condition):
    if condition is not True:
        raise CancellationEvidenceDenied("Invalid cancellation history")

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def valid_time(value):
    return type(value) is datetime and value.tzinfo is None

def valid_reason(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 1000
        and bool(value.strip())
    )

def index_records(rows, fields):
    require(type(rows) in (list, tuple))
    result = {}

    for row in rows:
        require(type(row) is dict)

        for field in fields:
            require(valid_id(row.get(field)))

        require(row["id"] not in result)
        result[row["id"]] = row

    return result

def verify_cancellations(task_id, vendor_id, driver_id,
                         cancellations, assignments,
                         events, workers, now):

    for value in (task_id, vendor_id, driver_id):
        require(valid_id(value))

    require(valid_time(now))

    cancellation_map = index_records(
        cancellations,
        ("id", "task_id", "vendor_id", "driver_worker_id",
         "assignment_id", "cancellation_event_id",
         "cancelled_by_user_id")
    )

    assignment_map = index_records(
        assignments, ("id", "task_id", "worker_id")
    )

    event_map = index_records(
        events, ("id", "task_id")
    )

    worker_map = index_records(
        workers, ("id", "user_id")
    )

    require(all(
        row["task_id"] == task_id
        for row in assignment_map.values()
    ))

    require(all(
        row["task_id"] == task_id
        for row in event_map.values()
    ))

    used_assignments = set()
    used_events = set()
    history = []

    for row in cancellation_map.values():

        require(row["task_id"] == task_id)
        require(row["vendor_id"] == vendor_id)
        require(valid_reason(row.get("reason")))

        cancelled = row.get("cancelled_at")
        require(valid_time(cancelled))
        require(cancelled <= now)

        aid = row["assignment_id"]
        eid = row["cancellation_event_id"]
        wid = row["driver_worker_id"]

        require(aid not in used_assignments)
        require(eid not in used_events)

        require(aid in assignment_map)
        require(eid in event_map)
        require(wid in worker_map)

        assignment = assignment_map[aid]
        event = event_map[eid]
        worker = worker_map[wid]

        require(assignment["worker_id"] == wid)
        require(worker.get("worker_type") == "DRIVER")

        require(
            worker["user_id"] == row["cancelled_by_user_id"]
        )

        require(
            assignment.get("assignment_method")
            == "DRIVER_ACCEPTANCE"
        )

        require(assignment.get("status") == "REVOKED")

        assigned = assignment.get("assigned_at")
        ended = assignment.get("ended_at")

        require(valid_time(assigned))
        require(valid_time(ended))
        require(assigned <= ended == cancelled)

        require(assignment.get("end_reason") == row["reason"])

        require(event.get("event_type") == CANCELLATION_EVENT)

        require(valid_id(event.get("actor_user_id")))
        require(
            event["actor_user_id"] == row["cancelled_by_user_id"]
        )

        require(event.get("new_status") == "AWAITING_ASSIGNMENT")
        require(event.get("previous_status") in (
            "ASSIGNED", "EN_ROUTE", "ON_SITE", "IN_PROGRESS"
        ))

        require(valid_time(event.get("created_at")))
        require(event["created_at"] == cancelled)

        details = event.get("event_details")
        require(type(details) is dict)

        for field, expected in (
            ("assignment_id", aid),
            ("driver_worker_id", wid),
        ):
            require(valid_id(details.get(field)))
            require(details[field] == expected)

        used_assignments.add(aid)
        used_events.add(eid)
        history.append(row)

    # A canonical cancellation event without its structured
    # cancellation record is incomplete evidence.
    require({
        row["id"] for row in event_map.values()
        if row.get("event_type") == CANCELLATION_EVENT
    } == used_events)

    # Every revoked driver assignment must have a verified
    # cancellation record until other revocation causes
    # receive a separately reviewed evidence contract.
    require({
        row["id"] for row in assignment_map.values()
        if row.get("status") == "REVOKED"
    } == used_assignments)

    history.sort(key=lambda row: row["cancelled_at"])

    require(len({
        row["cancelled_at"] for row in history
    }) == len(history))

    personal = [
        row for row in history
        if row["driver_worker_id"] == driver_id
    ]

    latest = history[-1] if history else None
    latest_personal = personal[-1] if personal else None

    return {
        "history_verified": True,
        "cancellation_verified": latest_personal is not None,
        "previously_cancelled": bool(personal),
        "latest_task_cancellation_id": (
            latest["id"] if latest else None
        ),
        "latest_driver_cancellation_id": (
            latest_personal["id"] if latest_personal else None
        ),
        "latest_task_cancelled_at": (
            latest["cancelled_at"] if latest else None
        ),
        "latest_driver_cancelled_at": (
            latest_personal["cancelled_at"]
            if latest_personal else None
        ),
    }
