"""GETMAN Option B controlled operational authority.

Offline policy candidate only.

This policy defines the permitted operation and request
boundary. It does not establish trusted evidence,
authenticate principals, grant device-data access,
acquire locks or authorize database writes.
"""
from types import MappingProxyType
from services.task_operation_registry_candidate import (
    role_eligible,
)
from services.driver_claim_request_v6_candidate import (
    validate_claim_request,
)

OPERATION = "GAS_TASK_CLAIM"

REQUEST_FIELDS = frozenset({
    "task_id",
    "offer_id",
    "offer_generation",
    "request_id",
})

REQUIRED_EVIDENCE = frozenset({
    "identity_verified",
    "account_active",
    "session_verified",
    "revision_verified",
    "worker_identity_verified",
    "worker_eligible",
    "winning_vendor_membership",
    "winning_vendor_eligible",
    "task_verified",
    "reservation_verified",
    "own_pending_offer",
    "generation_current",
    "claimable_task",
    "history_verified",
    "cross_history_verified",
    "reassignment_policy_satisfied",
    "task_assignment_check_verified",
    "driver_assignment_check_verified",
})

class OperationalPolicyDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise OperationalPolicyDenied(
            "Controlled operational policy denied"
        )

def evaluate_policy(
    operation,
    role,
    task_type,
    payload,
    evidence,
):
    require(type(operation) is str)
    require(operation == OPERATION)
    require(type(role) is str and role == "DRIVER")
    require(type(task_type) is str
            and task_type == "GAS_FILLING")

    require(role_eligible(
        operation, role, task_type
    ) is True)

    require(type(payload) is dict)
    require(set(payload) == REQUEST_FIELDS)

    validate_claim_request(payload)

    require(type(evidence) in (
        dict, MappingProxyType
    ))

    require(set(evidence) == REQUIRED_EVIDENCE)

    for field in REQUIRED_EVIDENCE:
        require(evidence[field] is True)

    # A policy match is not a trusted authorization.
    # The transaction repository must establish every
    # evidence item from verified locked records.

    return MappingProxyType({
        "operation": OPERATION,
        "authority_mode": "CONTROLLED_OPERATIONAL",
        "role": "DRIVER",
        "task_type": "GAS_FILLING",
        "policy_matched": True,
        "explicit_device_grants_required": False,
        "device_data_access": False,
        "secret_access": False,
        "data_logger_write": False,
    })
