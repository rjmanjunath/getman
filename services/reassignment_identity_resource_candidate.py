
"""Offline reassignment identity and resource composition.

Records must originate from trusted server-side repositories.
Caller must establish transaction ownership and required locks.

This component does not authorize renewal by itself.
Cancellation, generation and replay verification remain required.
"""

from datetime import datetime, timezone
from copy import deepcopy
from types import MappingProxyType

from services.reassignment_request_candidate import (
    validate_request,
    validate_renewal_time,
)

from services.transaction_authorization_candidate import (
    authorize_locked,
)

from services.task_resource_identity_candidate import (
    verify_resource,
)

from services.task_worker_identity_candidate import (
    verify_vendor_owner,
    verify_worker,
)

from services.task_assignment_evidence_candidate import (
    verify_assignments,
)


class ReassignmentIdentityResourceDenied(RuntimeError):
    pass


def require(condition):
    if condition is not True:
        raise ReassignmentIdentityResourceDenied(
            "Reassignment identity or resource denied"
        )


def valid_id(value):
    return type(value) is int and 0 < value < 2**64


RECORD_FIELDS = (
    "principal",
    "account",
    "session",
    "revision",
    "task",
    "auction",
    "award",
    "bid",
    "vendor",
    "slot",
    "target_worker",
    "target_account",
    "target_membership",
    "assignments",
)


def compose_identity_resource(payload, records, now):
    request = validate_request(payload)

    require(type(now) is datetime)
    require(now.tzinfo is None)

    require(validate_renewal_time(request, now) is True)

    require(type(records) is dict)
    require(set(records) == set(RECORD_FIELDS))

    r = deepcopy(records)

    for field in RECORD_FIELDS:
        if field not in ("revision", "assignments"):
            require(type(r[field]) is dict)

    principal = r["principal"]
    account = r["account"]
    session = r["session"]
    revision = r["revision"]

    actor_id = principal.get("user_id")
    role = principal.get("role")

    require(valid_id(actor_id))
    require(valid_id(revision))
    require(role in ("ADMIN", "VENDOR"))

    require(valid_id(account.get("id")))
    require(account["id"] == actor_id)

    epoch = int(
        now.replace(tzinfo=timezone.utc).timestamp()
    )

    require(
        authorize_locked(
            principal,
            account,
            session,
            revision,
            epoch,
        ) is True
    )

    task_id = request["task_id"]
    driver_id = request["driver_worker_id"]

    task = r["task"]
    vendor = r["vendor"]

    resource = verify_resource(
        task_id,
        task,
        r["auction"],
        r["award"],
        r["bid"],
        vendor,
        r["slot"],
    )

    for field in (
        "task_verified",
        "reservation_verified",
        "winning_vendor_eligible",
    ):
        require(resource.get(field) is True)

    require(task.get("task_type") == "GAS_FILLING")

    require(
        task.get("status") in (
            "AWAITING_ASSIGNMENT",
            "OFFERED",
        )
    )

    vendor_id = vendor["id"]

    owner = verify_vendor_owner(
        actor_id,
        vendor_id,
        vendor,
    )

    require(type(owner) is bool)

    if role == "VENDOR":
        require(owner is True)

    worker = verify_worker(
        driver_id,
        vendor_id,
        "DRIVER",
        r["target_worker"],
        r["target_account"],
        r["target_membership"],
    )

    require(worker.get("worker_id") == driver_id)

    require(
        worker.get("user_id")
        == r["target_worker"]["user_id"]
    )

    require(
        worker.get("target_driver_eligible") is True
    )

    require(
        worker.get("winning_vendor_membership") is True
    )

    assignment = verify_assignments(
        task_id,
        driver_id,
        "GAS_FILLING",
        r["assignments"],
    )

    require(assignment.get("unassigned_task") is True)
    require(assignment.get("active_assignment") is False)
    require(assignment.get("active_assignment_id") is None)
    require(assignment.get("active_worker_id") is None)

    require(
        all(
            row["status"] == "REVOKED"
            for row in r["assignments"]
        )
    )

    evidence = MappingProxyType({
        "identity_verified": True,
        "account_active": True,
        "session_verified": True,
        "revision_verified": True,
        "role_verified": True,
        "task_verified": True,
        "reservation_verified": True,
        "winning_vendor_eligible": True,
        "target_driver_identity_verified": True,
        "target_driver_eligible": True,
        "winning_vendor_membership": True,
        "unassigned_task": True,
        "winning_vendor_owned": owner,
        "fields_safe": True,
    })

    return MappingProxyType({
        "operation": "GAS_TASK_AUTHORIZE_REASSIGNMENT",
        "actor_user_id": actor_id,
        "actor_role": role,
        "actor_session_id": principal["session_id"],
        "authorization_revision": revision,
        "task_id": task_id,
        "vendor_id": vendor_id,
        "driver_worker_id": driver_id,
        "driver_user_id": worker["user_id"],
        "task_type": "GAS_FILLING",
        "task_status": task["status"],
        "expected_generation": request["expected_generation"],
        "request_id": request["request_id"],
        "reason": request["reason"],
        "expires_at": request["expires_at"],
        "evidence": evidence,
    })
