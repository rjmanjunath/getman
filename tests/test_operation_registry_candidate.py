"""Permanent offline operation registry regression tests."""

import pytest

from services.operation_registry_candidate import (
    OPERATIONS, get_operation,
)

# Independent expected operation contract.
ADMIN = frozenset({"ADMIN"})
ALL_ROLES = frozenset({
    "ADMIN", "SUBADMIN", "VENDOR", "DRIVER", "TECHNICIAN",
})
CONTRACT = {
    "PAYOUT": (ADMIN, "PAYOUT"),
    "REFUND": (ADMIN, "PAYMENT"),
    "FINANCIAL_ADJUSTMENT": (ADMIN, "FINANCIAL_RECORD"),
    "BLACKLIST": (ADMIN, "VENDOR"),
    "DEVICE_READ": (ALL_ROLES, "DEVICE"),
    "DASHBOARD_READ": (frozenset({"ADMIN", "SUBADMIN"}), "DASHBOARD"),
}


@pytest.mark.parametrize("code", tuple(CONTRACT))
def test_exact_operation_definition(code):
    definition = get_operation(code)
    roles, resource = CONTRACT[code]
    assert definition.code == code
    assert type(definition.allowed_roles) is frozenset
    assert definition.allowed_roles == roles
    assert definition.resource_kind == resource


def test_exact_registry_membership():
    assert set(OPERATIONS) == set(CONTRACT)


# Unknown and malformed operations must fail closed.
@pytest.mark.parametrize("code", (
    None, True, False, 1, [], {}, (), b"DEVICE_READ",
    "", "*", "UNKNOWN", "device_read", "payout",
    " DEVICE_READ", "DEVICE_READ ", "DEVICE_READ\n",
    "DEVICE_READ\x00", "DASHBOARD_READ ",
    "DEVICE_WRITE", "DEVICE_CONTROL",
    "DATA_LOGGER_WRITE", "DATA_LOGGER_DELETE",
    "DATA_LOGGER_UPDATE", "SQL_EXECUTE",
    "ADMIN_OVERRIDE", "READ_PRIVATE_KEY",
))
def test_unsupported_operation(code):
    assert get_operation(code) is None


def test_string_subclass_rejected():
    class OperationCode(str):
        pass
    assert get_operation(OperationCode("DEVICE_READ")) is None


@pytest.mark.parametrize("code", tuple(CONTRACT))
@pytest.mark.parametrize("role", tuple(sorted(ALL_ROLES)))
def test_role_eligibility(code, role):
    assert (role in get_operation(code).allowed_roles) == (
        role in CONTRACT[code][0])


def test_admin_only_policy_consistency():
    from services.role_policy_candidate import ADMIN_ONLY_OPERATIONS
    assert {k for k, v in OPERATIONS.items()
            if v.allowed_roles == ADMIN} == ADMIN_ONLY_OPERATIONS


def test_registry_rejects_mutation():
    with pytest.raises(TypeError):
        OPERATIONS["UNKNOWN"] = get_operation("DEVICE_READ")


def test_definition_rejects_mutation():
    from dataclasses import FrozenInstanceError
    with pytest.raises(FrozenInstanceError):
        get_operation("DEVICE_READ").code = "UNKNOWN"


def test_role_set_rejects_mutation():
    with pytest.raises(AttributeError):
        get_operation("PAYOUT").allowed_roles.add("DRIVER")
