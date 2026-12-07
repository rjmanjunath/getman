"""Offline coverage for the unified V2 creation policy and input contract."""

import pytest

from backend.account_management.account_input_v2 import (
    AccountInputError,
    validate_account_input_v2,
)
from backend.account_management.account_monitor import build_monitor_queries
from backend.account_management.creation_policy_v2 import (
    ACCOUNT_ROLES,
    decide_creation,
)
from backend.account_management.organization_policy_v2 import resolve_account_organization
from backend.auth.passwords_candidate import hash_password, verify_password


CREATION_TARGETS = {
    "SUPER_ADMIN": set(ACCOUNT_ROLES),
    "ADMIN": {"SUBADMIN", "VENDOR"},
    "SUBADMIN": {"VENDOR"},
    "VENDOR": {"DRIVER", "TECHNICIAN"},
    "DRIVER": set(),
    "TECHNICIAN": set(),
}


@pytest.mark.parametrize("actor", sorted(CREATION_TARGETS))
@pytest.mark.parametrize("target", sorted(ACCOUNT_ROLES))
def test_account_creation_hierarchy(actor, target):
    if target not in CREATION_TARGETS[actor]:
        with pytest.raises(PermissionError):
            decide_creation(creator_role=actor, target_role=target, creator_status="ACTIVE")
        return

    result = decide_creation(creator_role=actor, target_role=target, creator_status="ACTIVE")
    pending = actor in {"SUBADMIN", "VENDOR"}
    assert result.approval_required is pending
    assert result.user_status == ("PENDING" if pending else "ACTIVE")
    assert result.approval_role == ("ADMIN" if pending else None)


@pytest.mark.parametrize("requested", [None, 3, 4])
def test_vendor_can_only_create_in_own_organization(requested):
    arguments = dict(
        creator_role="VENDOR", creator_status="ACTIVE", target_role="DRIVER",
        actor_vendor_id=3, actor_vendor_status="APPROVED", requested_vendor_id=requested,
    )
    if requested == 4:
        with pytest.raises(PermissionError):
            resolve_account_organization(**arguments)
    else:
        assert resolve_account_organization(**arguments) == 3


def vendor_payload(password, confirmation):
    return dict(
        full_name="Fixture Vendor", username="fixture.vendor", employee_id="fixture-12",
        date_of_birth="1990-01-01", phone="+911234567890", email="fixture@example.test",
        business_name="Fixture Business", business_address="Fixture Address",
        password=password, confirm_password=confirmation,
    )


@pytest.mark.parametrize("password", ["abcdefgh", "é" * 36, "𐍈" * 18])
def test_password_accepts_eight_characters_and_exact_byte_boundary(password):
    data, validated = validate_account_input_v2("VENDOR", vendor_payload(password, password))
    assert data["employee_id"] == "fixture-12"
    assert validated == password
    assert "password" not in data
    assert "confirm_password" not in data


@pytest.mark.parametrize(("password", "confirmation"), [
    ("abcdefg", "abcdefg"),
    ("é" * 36 + "a", "é" * 36 + "a"),
    ("abcdefgh", "different"),
    ("abcdefg\x00", "abcdefg\x00"),
])
def test_password_rejects_short_overlong_mismatched_or_unhashable_input(password, confirmation):
    with pytest.raises(AccountInputError):
        validate_account_input_v2("VENDOR", vendor_payload(password, confirmation))


def test_password_boundary_uses_existing_bcrypt_verifier():
    password = "é" * 36
    digest = hash_password(password)
    assert verify_password(password, digest)
    assert not verify_password(password + "a", digest)


def test_scoped_lists_bind_actor_scope_in_list_count_and_summary():
    queries = build_monitor_queries("DRIVER", "field", "PENDING", 2, creator_id=8, vendor_id=11)
    for name, (sql, params) in queries.items():
        assert params[:3] == ("DRIVER", 8, 11)
        assert "a.actor_user_id=%s" in sql
        assert "vw.vendor_id=%s" in sql
        assert "other.vendor_id<>vw.vendor_id" in sql
        assert "u.username" not in sql
        if name == "list":
            assert params[-2:] == (25, 25)
