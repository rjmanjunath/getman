
"""Offline reassignment operational policy.

Approved scope:
GAS_TASK_AUTHORIZE_REASSIGNMENT only.

Evidence must originate from trusted server-side
verification under transaction-owned locks.

This policy does not authenticate evidence sources,
generate offers, assign drivers or execute SQL.
"""

from types import MappingProxyType
from services.task_operation_registry_candidate import (
    role_eligible,
)


class ReassignmentOperationalDenied(RuntimeError):
    pass


def require(condition):
    if condition is not True:
        raise ReassignmentOperationalDenied(
            "Reassignment operational authority denied"
        )


OPERATION = "GAS_TASK_AUTHORIZE_REASSIGNMENT"

REQUIRED_FLAGS = (
    "identity_verified",
    "account_active",
    "session_verified",
    "revision_verified",
    "role_verified",
    "task_verified",
    "reservation_verified",
    "winning_vendor_eligible",
    "history_verified",
    "cancellation_verified",
    "target_driver_identity_verified",
    "target_driver_eligible",
    "winning_vendor_membership",
    "unassigned_task",
    "generation_current",
    "fields_safe",
)

OWNERSHIP_FIELD = "winning_vendor_owned"


def evaluate_policy(operation, role, task_type, evidence):
    require(type(operation) is str)
    require(type(role) is str)
    require(type(task_type) is str)

    require(operation == OPERATION)
    require(role in ("ADMIN", "VENDOR"))
    require(task_type == "GAS_FILLING")

    require(
        role_eligible(operation, role, task_type)
        is True
    )

    require(type(evidence) is dict)

    require(
        set(evidence)
        == set(REQUIRED_FLAGS) | {OWNERSHIP_FIELD}
    )

    for field in REQUIRED_FLAGS:
        require(evidence[field] is True)

    owner = evidence[OWNERSHIP_FIELD]
    require(type(owner) is bool)

    if role == "VENDOR":
        require(owner is True)

    return MappingProxyType({
        "operation": OPERATION,
        "role": role,
        "task_type": task_type,
        "policy_matched": True,
        "authority_mode": (
            "CONTROLLED_ADMIN"
            if role == "ADMIN"
            else "CONTROLLED_OPERATIONAL"
        ),
        "winning_vendor_owned": owner,
        "explicit_permission_required": False,
        "explicit_device_grant_required": False,
        "explicit_field_grant_required": False,
        "fresh_offer_generation_required": True,
        "preserve_task_identity": True,
        "preserve_cancellation_history": True,
        "voluntary_acceptance_required": True,
        "automatic_assignment_allowed": False,
        "device_data_access": False,
        "secret_access": False,
        "data_logger_write": False,
    })
