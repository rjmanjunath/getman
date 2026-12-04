"""Offline combined gas task claim evidence.

Requires complete trusted transaction-scoped records.
Does not assign tasks or modify persistent records.
"""

from datetime import datetime

class ClaimEvidenceDenied(Exception):
    pass

def require(condition):
    if condition is not True:
        raise ClaimEvidenceDenied(
            "Invalid combined claim evidence"
        )

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def valid_generation(value):
    return type(value) is int and 0 <= value < 2**64

def valid_time(value):
    return type(value) is datetime and value.tzinfo is None

def verify_inputs(
    task_id, vendor_id, driver_id,
    offer_id, generation, task_type,
    task_status, now
):
    for value in (
        task_id, vendor_id, driver_id, offer_id
    ):
        require(valid_id(value))

    require(valid_generation(generation))
    require(valid_time(now))
    require(task_type == "GAS_FILLING")
    require(task_status == "OFFERED")

    return True


def integrate_assignment_evidence(
    task_id, driver_id, assignments,
    verify_assignments
):
    require(valid_id(task_id))
    require(valid_id(driver_id))
    require(type(assignments) in (list, tuple))
    require(callable(verify_assignments))

    result = verify_assignments(
        task_id, driver_id,
        "GAS_FILLING", assignments
    )

    require(type(result) is dict)
    require(result.get("active_assignment") is False)
    require(result.get("own_assignment") is False)
    require(result.get("unassigned_task") is True)

    require("active_assignment_id" in result)
    require("active_worker_id" in result)

    require(result["active_assignment_id"] is None)
    require(result["active_worker_id"] is None)

    return {
        "active_assignment": False,
        "own_assignment": False,
        "unassigned_task": True
    }


def integrate_cancellation_evidence(
    task_id, vendor_id, driver_id,
    cancellations, assignments,
    events, workers, now,
    verify_cancellations
):
    for value in (task_id, vendor_id, driver_id):
        require(valid_id(value))

    require(valid_time(now))
    require(callable(verify_cancellations))

    for rows in (
        cancellations, assignments, events, workers
    ):
        require(type(rows) in (list, tuple))

    result = verify_cancellations(
        task_id, vendor_id, driver_id,
        cancellations, assignments,
        events, workers, now
    )

    require(type(result) is dict)
    require(result.get("history_verified") is True)

    for key in (
        "cancellation_verified",
        "previously_cancelled"
    ):
        require(type(result.get(key)) is bool)

    require(
        result["cancellation_verified"]
        is result["previously_cancelled"]
    )

    for scope in ("task", "driver"):
        id_key = "latest_" + scope + "_cancellation_id"
        time_key = "latest_" + scope + "_cancelled_at"

        require(id_key in result)
        require(time_key in result)

        identity = result[id_key]
        timestamp = result[time_key]

        if identity is None:
            require(timestamp is None)
        else:
            require(valid_id(identity))
            require(valid_time(timestamp))
            require(timestamp <= now)

    require(
        result["previously_cancelled"]
        is (result["latest_driver_cancellation_id"] is not None)
    )

    require(
        bool(cancellations)
        is (result["latest_task_cancellation_id"] is not None)
    )

    if result["previously_cancelled"]:
        require(result["latest_task_cancelled_at"] is not None)
        require(
            result["latest_driver_cancelled_at"]
            <= result["latest_task_cancelled_at"]
        )

    return dict(result)


def integrate_offer_evidence(
    task_id, driver_id, offer_id,
    generation, task_status,
    assignment_evidence,
    generations, offers, now,
    verify_offer
):
    for value in (task_id, driver_id, offer_id):
        require(valid_id(value))

    require(valid_generation(generation))
    require(valid_time(now))
    require(task_status == "OFFERED")
    require(callable(verify_offer))

    require(type(assignment_evidence) is dict)
    require(
        assignment_evidence.get("active_assignment")
        is False
    )
    require(
        assignment_evidence.get("unassigned_task")
        is True
    )

    require(type(generations) in (list, tuple))
    require(type(offers) in (list, tuple))

    result = verify_offer(
        task_id, driver_id, offer_id,
        generation, task_status,
        assignment_evidence["active_assignment"],
        generations, offers, now
    )

    require(type(result) is dict)

    for key in (
        "generation_current",
        "own_pending_offer",
        "claimable_task"
    ):
        require(result.get(key) is True)

    return {
        "generation_current": True,
        "own_pending_offer": True,
        "claimable_task": True
    }


def build_history_verifier(
    task_id, vendor_id, driver_id,
    cancellations, assignments,
    events, workers, now,
    cancellation_evidence,
    verify_cancellations
):
    for value in (task_id, vendor_id, driver_id):
        require(valid_id(value))

    require(valid_time(now))
    require(callable(verify_cancellations))
    require(type(cancellation_evidence) is dict)
    require(
        cancellation_evidence.get("history_verified")
        is True
    )

    expected = dict(cancellation_evidence)

    def verify_history(
        requested_task, requested_vendor,
        requested_cancellations,
        requested_assignments,
        requested_now
    ):
        require(valid_id(requested_task))
        require(valid_id(requested_vendor))
        require(valid_time(requested_now))

        require(requested_task == task_id)
        require(requested_vendor == vendor_id)
        require(requested_now == now)

        require(
            requested_cancellations is cancellations
        )
        require(
            requested_assignments is assignments
        )

        actual = integrate_cancellation_evidence(
            task_id, vendor_id, driver_id,
            cancellations, assignments,
            events, workers, now,
            verify_cancellations
        )

        require(actual == expected)
        return True

    return verify_history


def build_authority_verifier(
    task_id, vendor_id,
    authorizations, now,
    verify_historical_authority
):
    from copy import deepcopy

    require(valid_id(task_id))
    require(valid_id(vendor_id))
    require(valid_time(now))
    require(callable(verify_historical_authority))
    require(type(authorizations) in (list, tuple))

    records = {}

    for row in authorizations:
        require(type(row) is dict)

        for key in (
            "id", "task_id", "vendor_id",
            "authorized_by_user_id"
        ):
            require(valid_id(row.get(key)))

        require(row["task_id"] == task_id)
        require(row["vendor_id"] == vendor_id)
        require(row["id"] not in records)

        require(row.get("authorized_by_role")
                in ("ADMIN", "VENDOR"))

        require(valid_time(row.get("authorized_at")))
        require(row["authorized_at"] <= now)

        records[row["id"]] = deepcopy(row)

    def verify_authority(
        grant_id, actor_user_id,
        role, requested_vendor,
        authorized_at
    ):
        require(valid_id(grant_id))
        require(valid_id(actor_user_id))
        require(valid_id(requested_vendor))
        require(valid_time(authorized_at))

        require(requested_vendor == vendor_id)
        require(grant_id in records)

        record = records[grant_id]

        require(record["authorized_by_user_id"]
                == actor_user_id)
        require(record["authorized_by_role"] == role)
        require(record["authorized_at"] == authorized_at)

        matches = [
            row for row in authorizations
            if row.get("id") == grant_id
        ]

        require(len(matches) == 1)
        require(matches[0] == record)

        require(
            verify_historical_authority(
                deepcopy(record)
            ) is True
        )

        require(matches[0] == record)

        return True

    return verify_authority


def integrate_reassignment_evidence(
    task_id, vendor_id, driver_id,
    generation, generations,
    cancellations, authorizations,
    assignments, events, workers, now,
    cancellation_evidence,
    verify_cancellations,
    verify_historical_authority,
    verify_reassignment
):
    for value in (task_id, vendor_id, driver_id):
        require(valid_id(value))

    require(valid_generation(generation))
    require(valid_time(now))
    require(callable(verify_reassignment))

    history = build_history_verifier(
        task_id, vendor_id, driver_id,
        cancellations, assignments,
        events, workers, now,
        cancellation_evidence,
        verify_cancellations
    )

    authority = build_authority_verifier(
        task_id, vendor_id,
        authorizations, now,
        verify_historical_authority
    )

    result = verify_reassignment(
        task_id, vendor_id, driver_id,
        generation, generations,
        cancellations, authorizations,
        assignments, history, authority, now
    )

    require(type(result) is dict)

    for key in (
        "generation_current",
        "reassignment_policy_satisfied"
    ):
        require(result.get(key) is True)

    for key in (
        "renewal_verified",
        "personal_authorization_required",
        "personal_authorization_valid"
    ):
        require(type(result.get(key)) is bool)

    personal = result["personal_authorization_required"]

    require(
        personal is
        cancellation_evidence["previously_cancelled"]
    )

    require(
        result["renewal_verified"] is
        bool(cancellations)
    )

    require("authorization_id" in result)

    if personal:
        require(
            result["personal_authorization_valid"]
            is True
        )
        require(valid_id(result["authorization_id"]))

        matches = [
            row for row in authorizations
            if row["id"] == result["authorization_id"]
        ]

        require(len(matches) == 1)

        grant = matches[0]

        require(grant["driver_worker_id"] == driver_id)
        require(grant["offer_generation"] == generation)
        require(grant["status"] == "ACTIVE")
        require(now < grant["expires_at"])

        require(
            grant["cancellation_id"] ==
            cancellation_evidence[
                "latest_driver_cancellation_id"
            ]
        )

    else:
        require(
            result["personal_authorization_valid"]
            is False
        )
        require(result["authorization_id"] is None)

    return dict(result)


def verify_assignment_offer_history(
    task_id, assignments, generations, offers, now
):
    require(valid_id(task_id))
    require(valid_time(now))

    for rows in (assignments, generations, offers):
        require(type(rows) in (list, tuple))

        for row in rows:
            require(type(row) is dict)
            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)

    generation_map = {}

    for row in generations:
        number = row.get("offer_generation")
        require(valid_generation(number))
        require(number not in generation_map)
        generation_map[number] = row

    accepted = {}
    seen_offers = set()

    for row in offers:
        oid = row.get("id")
        require(valid_id(oid))
        require(oid not in seen_offers)
        seen_offers.add(oid)

        number = row.get("offer_generation")
        require(valid_generation(number))
        require(number in generation_map)

        if row.get("status") != "ACCEPTED":
            continue

        require(number not in accepted)
        require(valid_id(row.get("driver_worker_id")))
        require(valid_time(row.get("accepted_at")))
        require(row["accepted_at"] <= now)

        generation = generation_map[number]

        require(generation["status"] == "CLOSED")
        require(
            generation["closed_at"] ==
            row["accepted_at"]
        )

        accepted[number] = row

    ordered = []
    seen_assignments = set()
    matched = set()

    for row in assignments:
        aid = row.get("id")
        require(valid_id(aid))
        require(aid not in seen_assignments)
        seen_assignments.add(aid)

        require(valid_id(row.get("worker_id")))
        require(row.get("assignment_method")
                == "DRIVER_ACCEPTANCE")
        require(row.get("status") == "REVOKED")

        start = row.get("assigned_at")
        end = row.get("ended_at")

        require(valid_time(start))
        require(valid_time(end))
        require(start <= end <= now)

        matches = [
            number for number, offer in accepted.items()
            if offer["driver_worker_id"] == row["worker_id"]
            and offer["accepted_at"] == start
        ]

        require(len(matches) == 1)
        require(matches[0] not in matched)
        matched.add(matches[0])

        ordered.append((start, end))

    require(matched == set(accepted))

    ordered.sort()

    for previous, current in zip(ordered, ordered[1:]):
        require(previous[1] <= current[0])
        require(previous[0] < current[0])

    return True


def verify_cancellation_generation_history(
    task_id, generation, cancellations,
    assignments, generations, offers, now
):
    require(valid_id(task_id))
    require(valid_generation(generation))
    require(valid_time(now))

    for rows in (
        cancellations, assignments, generations, offers
    ):
        require(type(rows) in (list, tuple))

        for row in rows:
            require(type(row) is dict)
            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)

    current = [
        row for row in generations
        if row.get("status") == "OPEN"
    ]

    require(len(current) == 1)
    require(current[0]["offer_generation"] == generation)

    opened_at = current[0].get("created_at")
    require(valid_time(opened_at))
    require(opened_at <= now)

    seen = set()
    cancelled_assignments = set()
    cancellation_times = []

    for row in cancellations:
        cid = row.get("id")
        aid = row.get("assignment_id")
        driver = row.get("driver_worker_id")
        cancelled = row.get("cancelled_at")

        for value in (cid, aid, driver):
            require(valid_id(value))

        require(cid not in seen)
        require(aid not in cancelled_assignments)
        require(valid_time(cancelled))
        require(cancelled <= opened_at)

        seen.add(cid)
        cancelled_assignments.add(aid)
        cancellation_times.append(cancelled)

        matches = [
            item for item in assignments
            if item.get("id") == aid
        ]

        require(len(matches) == 1)
        assignment = matches[0]

        require(assignment["worker_id"] == driver)
        require(assignment["status"] == "REVOKED")
        require(assignment["ended_at"] == cancelled)

        accepted = [
            offer for offer in offers
            if offer.get("status") == "ACCEPTED"
            and offer.get("driver_worker_id") == driver
            and offer.get("accepted_at") ==
                assignment["assigned_at"]
        ]

        require(len(accepted) == 1)

        previous = accepted[0]["offer_generation"]

        require(valid_generation(previous))
        require(previous < generation)

        for item in generations:
            number = item["offer_generation"]

            if number <= previous:
                require(item["status"] == "CLOSED")
                require(valid_time(item["closed_at"]))
                require(item["closed_at"] <= cancelled)

            else:
                require(valid_time(item["created_at"]))
                require(item["created_at"] >= cancelled)

    require(
        len(set(cancellation_times)) ==
        len(cancellation_times)
    )

    require(
        cancelled_assignments ==
        {row["id"] for row in assignments}
    )

    if not cancellations:
        require(generation == 0)
        require(len(generations) == 1)

    else:
        require(generation > 0)
        require(opened_at >= max(cancellation_times))

    return True



def verify_historical_personal_acceptance(
    grant, accepted_offer, assignments
):
    require(type(grant) is dict)
    require(type(accepted_offer) is dict)

    driver = accepted_offer.get("driver_worker_id")
    accepted_at = accepted_offer.get("accepted_at")

    require(valid_id(driver))
    require(valid_time(accepted_at))

    previously_cancelled = False

    for assignment in assignments:
        if assignment.get("worker_id") != driver:
            continue

        require(valid_time(assignment.get("assigned_at")))
        require(valid_time(assignment.get("ended_at")))

        if (
            assignment.get("status") == "REVOKED"
            and assignment["assigned_at"] < accepted_at
            and assignment["ended_at"] <= accepted_at
        ):
            previously_cancelled = True

    if previously_cancelled:
        require(grant["driver_worker_id"] == driver)
        require(grant["status"] == "CONSUMED")
        require(valid_time(grant.get("authorized_at")))
        require(valid_time(grant.get("expires_at")))
        require(
            grant["authorized_at"]
            <= accepted_at
            < grant["expires_at"]
        )

    return True



def verify_historical_grant_closure(grant, accepted_offer):
    require(type(grant) is dict)
    require(type(accepted_offer) is dict)

    authorized = grant.get("authorized_at")
    expires = grant.get("expires_at")
    closed = grant.get("closed_at")
    accepted = accepted_offer.get("accepted_at")

    for timestamp in (
        authorized, expires, closed, accepted
    ):
        require(valid_time(timestamp))

    require(authorized < expires)
    require(authorized <= accepted)
    require(authorized <= closed)

    status = grant.get("status")

    if status == "CONSUMED":
        require(closed == accepted)
        require(accepted < expires)

    elif status == "SUPERSEDED":
        require(closed == accepted)
        require(accepted < expires)

    elif status == "EXPIRED":
        require(expires <= closed <= accepted)

    else:
        require(False)

    return True


def verify_authorization_generation_history(
    task_id, vendor_id, generations,
    authorizations, assignments, offers, now
):
    require(valid_id(task_id))
    require(valid_id(vendor_id))
    require(valid_time(now))

    for rows in (
        generations, authorizations, assignments, offers
    ):
        require(type(rows) in (list, tuple))

        for row in rows:
            require(type(row) is dict)
            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)

    generation_map = {}

    for row in generations:
        number = row.get("offer_generation")
        require(valid_generation(number))
        require(number not in generation_map)
        generation_map[number] = row

    ordered_generations = sorted(generation_map)
    require(
        ordered_generations
        == list(range(len(ordered_generations)))
    )

    require(0 in generation_map)

    grant_map = {}
    grant_ids = set()

    for row in authorizations:
        gid = row.get("id")
        number = row.get("offer_generation")

        require(valid_id(gid))
        require(gid not in grant_ids)
        grant_ids.add(gid)

        require(valid_id(row.get("vendor_id")))
        require(row["vendor_id"] == vendor_id)

        require(valid_generation(number))
        require(number > 0)
        require(number in generation_map)
        require(number not in grant_map)

        generation = generation_map[number]

        require(valid_time(row.get("authorized_at")))
        require(row["authorized_at"] <= now)

        require(
            row["authorized_at"] ==
            generation["created_at"]
        )

        status = row.get("status")

        require(status in (
            "ACTIVE", "CONSUMED", "REVOKED",
            "SUPERSEDED", "EXPIRED"
        ))

        accepted = [
            offer for offer in offers
            if offer.get("offer_generation") == number
            and offer.get("status") == "ACCEPTED"
        ]

        require(len(accepted) <= 1)

        if accepted:
            require(
                verify_historical_grant_closure(
                    row, accepted[0]
                )
            )

        if accepted:
            require(
                verify_historical_personal_acceptance(
                    row, accepted[0], assignments
                )
            )

        if status == "ACTIVE":
            require(generation["status"] == "OPEN")
            require(not accepted)

        if status == "CONSUMED":
            require(generation["status"] == "CLOSED")
            require(len(accepted) == 1)

            offer = accepted[0]

            require(
                offer["driver_worker_id"] ==
                row["driver_worker_id"]
            )

            aid = row.get("consumed_assignment_id")
            require(valid_id(aid))

            matches = [
                item for item in assignments
                if item.get("id") == aid
            ]

            require(len(matches) == 1)

            assignment = matches[0]

            require(
                assignment["worker_id"] ==
                row["driver_worker_id"]
            )

            require(
                assignment["assigned_at"] ==
                offer["accepted_at"] ==
                row["closed_at"] ==
                generation["closed_at"]
            )

        elif accepted:
            require(status in ("SUPERSEDED", "EXPIRED"))

            require(
                accepted[0]["driver_worker_id"] !=
                row["driver_worker_id"]
            )

        grant_map[number] = row

    require(
        set(grant_map) ==
        (set(generation_map) - {0})
    )

    return True


def evaluate_claim_evidence(
    task_id, vendor_id, driver_id,
    offer_id, generation,
    task_type, task_status,
    assignments, cancellations,
    events, workers,
    generations, offers, authorizations,
    now,
    verify_assignments,
    verify_cancellations,
    verify_offer,
    verify_reassignment,
    verify_historical_authority
):
    from copy import deepcopy

    verify_inputs(
        task_id, vendor_id, driver_id,
        offer_id, generation,
        task_type, task_status, now
    )

    for callback in (
        verify_assignments,
        verify_cancellations,
        verify_offer,
        verify_reassignment,
        verify_historical_authority
    ):
        require(callable(callback))

    records = (
        assignments, cancellations,
        events, workers,
        generations, offers, authorizations
    )

    for rows in records:
        require(type(rows) in (list, tuple))

    (
        assignments, cancellations,
        events, workers,
        generations, offers, authorizations
    ) = deepcopy(records)

    snapshot = (
        assignments, cancellations,
        events, workers,
        generations, offers, authorizations
    )

    original = deepcopy(snapshot)

    assignment_evidence = integrate_assignment_evidence(
        task_id, driver_id,
        assignments, verify_assignments
    )

    cancellation_evidence = integrate_cancellation_evidence(
        task_id, vendor_id, driver_id,
        cancellations, assignments,
        events, workers, now,
        verify_cancellations
    )

    offer_evidence = integrate_offer_evidence(
        task_id, driver_id, offer_id,
        generation, task_status,
        assignment_evidence,
        generations, offers, now,
        verify_offer
    )

    reassignment_evidence = integrate_reassignment_evidence(
        task_id, vendor_id, driver_id,
        generation, generations,
        cancellations, authorizations,
        assignments, events, workers, now,
        cancellation_evidence,
        verify_cancellations,
        verify_historical_authority,
        verify_reassignment
    )

    require(verify_assignment_offer_history(
        task_id, assignments,
        generations, offers, now
    ))

    require(verify_cancellation_generation_history(
        task_id, generation, cancellations,
        assignments, generations, offers, now
    ))

    require(verify_authorization_generation_history(
        task_id, vendor_id, generations,
        authorizations, assignments, offers, now
    ))

    require(snapshot == original)

    return {
        "task_id": task_id,
        "vendor_id": vendor_id,
        "driver_id": driver_id,
        "offer_id": offer_id,
        "offer_generation": generation,
        "active_assignment": False,
        "unassigned_task": True,
        "history_verified": True,
        "generation_current": True,
        "own_pending_offer": True,
        "claimable_task": True,
        "reassignment_policy_satisfied": True,
        "renewal_verified":
            reassignment_evidence["renewal_verified"],
        "previously_cancelled":
            cancellation_evidence["previously_cancelled"],
        "personal_authorization_required":
            reassignment_evidence[
                "personal_authorization_required"
            ],
        "personal_authorization_valid":
            reassignment_evidence[
                "personal_authorization_valid"
            ],
        "authorization_id":
            reassignment_evidence["authorization_id"],
        "cross_history_verified": True
    }
