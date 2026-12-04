
"""Offline GETMAN role and operational authorization policy."""

from dataclasses import dataclass

from services.authorization_models_candidate import (
    Role, VendorStatus,
)


ADMIN_ONLY_OPERATIONS = frozenset({
    "PAYOUT",
    "REFUND",
    "FINANCIAL_ADJUSTMENT",
    "BLACKLIST",
})

RESTRICTED_FIELD_CATEGORIES = frozenset({
    "COMPETITOR_BID",
    "DRIVER_FINANCIAL",
})


@dataclass(frozen=True, slots=True)
class RolePolicyDecision:
    allowed: bool
    reason_code: str


def _deny(reason):
    return RolePolicyDecision(False, reason)


def evaluate_role_scope(
    role,
    *,
    operation_code,
    permission_granted,
    device_granted,
    field_granted,
    is_own_vendor=False,
    assigned_gas_task=False,
    assigned_service_task=False,
    vendor_status=None,
    vendor_operational_enabled=False,
    is_new_operation=False,
    requested_field_categories=(),
):
    """Evaluate role, resource scope and operational eligibility."""

    if type(role) is not Role:
        return _deny("INVALID_ROLE")

    if type(operation_code) is not str or not operation_code:
        return _deny("INVALID_OPERATION")

    bool_values = (
        permission_granted,
        device_granted,
        field_granted,
        is_own_vendor,
        assigned_gas_task,
        assigned_service_task,
        vendor_operational_enabled,
        is_new_operation,
    )

    if any(type(value) is not bool for value in bool_values):
        return _deny("INVALID_POLICY_INPUT")

    if type(requested_field_categories) is not tuple:
        return _deny("INVALID_FIELD_CATEGORIES")

    if any(type(x) is not str for x in requested_field_categories):
        return _deny("INVALID_FIELD_CATEGORIES")

    # Customer authentication does not grant operational access.
    if role is Role.CUSTOMER:
        return _deny("CUSTOMER_SCOPE_NOT_IMPLEMENTED")

    if operation_code in ADMIN_ONLY_OPERATIONS:
        if role is not Role.ADMIN:
            return _deny("ADMIN_ONLY_OPERATION")

    if role is Role.ADMIN:
        return RolePolicyDecision(True, "AUTHORIZED_ADMIN")

    if RESTRICTED_FIELD_CATEGORIES.intersection(
        requested_field_categories
    ):
        return _deny("RESTRICTED_FIELD_CATEGORY")

    if not permission_granted:
        return _deny("PERMISSION_NOT_GRANTED")

    if not device_granted:
        return _deny("DEVICE_NOT_GRANTED")

    if not field_granted:
        return _deny("FIELD_NOT_GRANTED")

    if role is Role.SUBADMIN:
        return RolePolicyDecision(
            True, "AUTHORIZED_EXPLICIT_DELEGATION"
        )

    if role is Role.VENDOR:
        if not is_own_vendor:
            return _deny("VENDOR_SCOPE_MISMATCH")

        if is_new_operation:
            if type(vendor_status) is not VendorStatus:
                return _deny("INVALID_VENDOR_STATUS")

            if vendor_status is not VendorStatus.APPROVED:
                return _deny("VENDOR_NOT_APPROVED")

            if not vendor_operational_enabled:
                return _deny("VENDOR_OPERATION_DISABLED")

        return RolePolicyDecision(True, "AUTHORIZED_OWN_VENDOR")

    if role is Role.DRIVER:
        if not assigned_gas_task:
            return _deny("GAS_TASK_NOT_ASSIGNED")

        return RolePolicyDecision(True, "AUTHORIZED_ASSIGNED_GAS_TASK")

    if role is Role.TECHNICIAN:
        if not assigned_service_task:
            return _deny("SERVICE_TASK_NOT_ASSIGNED")

        return RolePolicyDecision(
            True, "AUTHORIZED_ASSIGNED_SERVICE_TASK"
        )

    return _deny("ROLE_NOT_SUPPORTED")
