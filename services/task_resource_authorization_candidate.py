
"""Offline resource policy. Evidence must be trusted server-side."""

def authorize_resource(operation, role, task_type, evidence, role_eligible):
    if role_eligible(operation, role, task_type) is not True:
        return False
    if type(evidence) is not dict:
        return False

    def require(*names):
        return all(evidence.get(name) is True for name in names)

    if not require("identity_verified", "task_verified",
                   "session_verified", "revision_verified",
                   "fields_safe"):
        return False

    if role != "ADMIN":
        if not require("permission_granted", "device_granted",
                       "fields_granted"):
            return False

    if operation == "TASK_READ":
        if role in ("ADMIN", "SUBADMIN"):
            return True
        if role == "VENDOR":
            return require("winning_vendor_owned")
        return require("own_assignment")

    if not require("reservation_verified"):
        return False

    if operation == "GAS_TASK_CLAIM":
        return require(
            "worker_identity_verified", "worker_eligible",
            "winning_vendor_membership", "own_pending_offer",
            "generation_current", "claimable_task",
            "reassignment_policy_satisfied"
        )

    if operation == "GAS_TASK_CANCEL_ASSIGNMENT":
        return require(
            "worker_identity_verified", "own_assignment",
            "active_assignment", "cancellation_allowed"
        )

    if operation == "GAS_TASK_AUTHORIZE_REASSIGNMENT":
        if role == "VENDOR" and not require("winning_vendor_owned"):
            return False
        return require(
            "winning_vendor_eligible", "cancellation_verified",
            "target_driver_eligible", "unassigned_task",
            "generation_current"
        )

    if operation == "SERVICE_TASK_ASSIGN_TECHNICIAN":
        return require(
            "winning_vendor_owned", "winning_vendor_eligible",
            "target_technician_eligible", "unassigned_task"
        )

    return False
