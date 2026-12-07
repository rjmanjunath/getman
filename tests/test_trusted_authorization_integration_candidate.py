"""Offline trusted authentication and authorization integration tests."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from backend.auth.jwt_candidate import issue_access_token
from backend.auth.session_lifecycle_candidate import SessionRecord
from backend.auth.trusted_principal_candidate import (
    TrustedIdentityRecord, authenticate_access_token,
)
from services.authorization_models_candidate import (
    Role, AccountStatus, AuthorizationPrincipal, AuthorizationSnapshot,
    VendorContext, VendorType, VendorStatus,
    WorkerContext, WorkerType, WorkerApprovalStatus,
    WorkerAvailabilityStatus, MembershipContext, MembershipStatus,
    PermissionGrant, DeviceGrant, FieldGrant,
)
from services.role_policy_candidate import evaluate_role_scope
from services.device_scope_policy_candidate import evaluate_device_scope
from services.authorization_runtime_candidate import authorize_device_field

USER_ID = 100
ADMIN_ID = 99
REVISION = 7
ISSUER = "getman-integration-test"
AUDIENCE = "getman-test-api"
KEY_ID = "synthetic-integration-key"
SESSION_ID = "synthetic-integration-session"
PERMISSION_CODE = "DEVICE_READ"
DEVICE_ID = "TEST-001"
FIELD_CODE = "GAS_LEVEL_READ"
NON_OPERATIONAL_ROLES = (Role.SUPER_ADMIN, Role.CUSTOMER)


@pytest.fixture
def authenticated_principal():
    def build(role):
        key = Ed25519PrivateKey.generate()
        now = datetime.now(timezone.utc)
        session = SessionRecord(
            session_id=SESSION_ID, user_id=USER_ID,
            issued_at=now - timedelta(minutes=5),
            expires_at=now + timedelta(hours=1),
            last_activity_at=now - timedelta(seconds=10),
            authorization_revision=REVISION,
        )
        record = TrustedIdentityRecord(
            USER_ID, AccountStatus.ACTIVE, (role,), session, REVISION
        )
        calls = []

        def lookup(*, user_id, session_id):
            calls.append((user_id, session_id))
            return record

        token = issue_access_token(
            private_key=key, key_id=KEY_ID, issuer=ISSUER,
            audience=AUDIENCE, subject=str(USER_ID),
            session_id=SESSION_ID, authorization_revision=REVISION,
        )
        principal = authenticate_access_token(
            token, public_keys={KEY_ID: key.public_key()},
            issuer=ISSUER, audience=AUDIENCE, identity_lookup=lookup,
        )
        assert type(principal) is AuthorizationPrincipal
        assert calls == [(USER_ID, SESSION_ID)]
        assert principal.role is role
        return principal
    return build


def business_context(role, now):
    if role in (Role.ADMIN, Role.SUBADMIN, Role.SUPER_ADMIN, Role.CUSTOMER):
        return (), (), ()
    vendor = VendorContext(
        vendor_id=10,
        owner_user_id=USER_ID if role is Role.VENDOR else 200,
        vendor_type=VendorType.BOTH,
        status=VendorStatus.APPROVED,
        operational_enabled=True,
    )
    if role is Role.VENDOR:
        return (vendor,), (), ()
    assert role in (Role.DRIVER, Role.TECHNICIAN)
    worker = WorkerContext(
        worker_id=20, user_id=USER_ID,
        worker_type=WorkerType.DRIVER if role is Role.DRIVER else WorkerType.TECHNICIAN,
        approval_status=WorkerApprovalStatus.APPROVED,
        availability_status=WorkerAvailabilityStatus.AVAILABLE,
    )
    membership = MembershipContext(
        membership_id=30, vendor_id=10, worker_id=20,
        membership_status=MembershipStatus.ACTIVE,
        joined_at=now - timedelta(days=1),
    )
    return (vendor,), (worker,), (membership,)


def make_snapshot(principal):
    now = datetime.now(timezone.utc)
    vendors, workers, memberships = business_context(principal.role, now)
    permission = PermissionGrant(
        40, principal.user_id, PERMISSION_CODE,
        ADMIN_ID, now - timedelta(hours=3),
    )
    device = DeviceGrant(
        50, 40, principal.user_id, DEVICE_ID,
        ADMIN_ID, now - timedelta(hours=2),
    )
    field = FieldGrant(
        60, 50, principal.user_id, DEVICE_ID, FIELD_CODE,
        ADMIN_ID, now - timedelta(hours=1),
    )
    return AuthorizationSnapshot(
        principal=principal, captured_at=now,
        authorization_revision=principal.session.authorization_revision,
        vendors=vendors, workers=workers, memberships=memberships,
        permissions=(permission,), devices=(device,), fields=(field,),
    )


@pytest.mark.parametrize("role", tuple(Role))
def test_authenticated_snapshot_compatibility(authenticated_principal, role):
    principal = authenticated_principal(role)
    snapshot = make_snapshot(principal)
    assert type(snapshot) is AuthorizationSnapshot
    assert snapshot.principal is principal
    assert principal.user_id == USER_ID
    assert principal.subject == str(USER_ID)
    assert principal.role is role
    assert principal.account_status is AccountStatus.ACTIVE
    assert principal.session.user_id == USER_ID
    assert principal.session.session_id == SESSION_ID
    assert principal.session.authorization_revision == REVISION
    assert snapshot.authorization_revision == REVISION
    assert snapshot.permissions[0].user_id == USER_ID
    assert snapshot.devices[0].user_id == USER_ID
    assert snapshot.fields[0].user_id == USER_ID
    snapshot.__post_init__()


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("collection", ("permissions", "devices", "fields"))
def test_cross_user_grant_rejected(authenticated_principal, role, collection):
    snapshot = make_snapshot(authenticated_principal(role))
    foreign = replace(getattr(snapshot, collection)[0], user_id=999)
    with pytest.raises(ValueError, match="recipient mismatch"):
        replace(snapshot, **{collection: (foreign,)})


@pytest.mark.parametrize("role", tuple(Role))
def test_snapshot_revision_mismatch_rejected(authenticated_principal, role):
    snapshot = make_snapshot(authenticated_principal(role))
    with pytest.raises(ValueError, match="Authorization revision mismatch"):
        replace(snapshot, authorization_revision=REVISION + 1)


@pytest.mark.parametrize("missing", (True, False))
def test_vendor_identity_rejected(authenticated_principal, missing):
    snapshot = make_snapshot(authenticated_principal(Role.VENDOR))
    vendors = () if missing else (replace(snapshot.vendors[0], owner_user_id=999),)
    with pytest.raises(ValueError, match="Vendor identity missing"):
        replace(snapshot, vendors=vendors)


@pytest.mark.parametrize("role", (Role.DRIVER, Role.TECHNICIAN))
@pytest.mark.parametrize("fault", ("missing", "foreign", "wrong_type"))
def test_worker_identity_rejected(authenticated_principal, role, fault):
    snapshot = make_snapshot(authenticated_principal(role))
    worker = snapshot.workers[0]
    opposite = WorkerType.TECHNICIAN if role is Role.DRIVER else WorkerType.DRIVER
    workers = {
        "missing": (),
        "foreign": (replace(worker, user_id=999),),
        "wrong_type": (replace(worker, worker_type=opposite),),
    }[fault]
    with pytest.raises(ValueError, match="Worker identity or role mismatch"):
        replace(snapshot, workers=workers, memberships=())


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("operation", (
    "PAYOUT", "REFUND", "FINANCIAL_ADJUSTMENT", "BLACKLIST",
))
def test_authenticated_admin_only_operations(authenticated_principal, role, operation):
    principal = authenticated_principal(role)
    decision = evaluate_role_scope(
        principal.role, operation_code=operation,
        permission_granted=True, device_granted=True,
        field_granted=True, is_own_vendor=True,
        assigned_gas_task=True, assigned_service_task=True,
        vendor_status=VendorStatus.APPROVED,
        vendor_operational_enabled=True, is_new_operation=True,
    )
    assert decision.allowed is (role is Role.ADMIN)
    expected = "AUTHORIZED_ADMIN" if role is Role.ADMIN else "ADMIN_ONLY_OPERATION"
    if role is Role.CUSTOMER:
        expected = "CUSTOMER_SCOPE_NOT_IMPLEMENTED"
    assert decision.reason_code == expected


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("category", ("COMPETITOR_BID", "DRIVER_FINANCIAL"))
def test_authenticated_restricted_fields(authenticated_principal, role, category):
    principal = authenticated_principal(role)
    decision = evaluate_role_scope(
        principal.role, operation_code=PERMISSION_CODE,
        permission_granted=True, device_granted=True,
        field_granted=True, is_own_vendor=True,
        assigned_gas_task=True, assigned_service_task=True,
        vendor_status=VendorStatus.APPROVED,
        vendor_operational_enabled=True, is_new_operation=True,
        requested_field_categories=(category,),
    )
    assert decision.allowed is (role is Role.ADMIN)
    expected = "AUTHORIZED_ADMIN" if role is Role.ADMIN else "RESTRICTED_FIELD_CATEGORY"
    if role is Role.CUSTOMER:
        expected = "CUSTOMER_SCOPE_NOT_IMPLEMENTED"
    assert decision.reason_code == expected


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("missing,reason", (
    ("permission_granted", "PERMISSION_NOT_GRANTED"),
    ("device_granted", "DEVICE_NOT_GRANTED"),
    ("field_granted", "FIELD_NOT_GRANTED"),
))
def test_authenticated_missing_grant(authenticated_principal, role, missing, reason):
    principal = authenticated_principal(role)
    flags = dict(permission_granted=True, device_granted=True, field_granted=True)
    flags[missing] = False
    decision = evaluate_role_scope(
        principal.role, operation_code=PERMISSION_CODE,
        is_own_vendor=True, assigned_gas_task=True,
        assigned_service_task=True, vendor_status=VendorStatus.APPROVED,
        vendor_operational_enabled=True, is_new_operation=True,
        **flags,
    )
    assert decision.allowed is (role is Role.ADMIN)
    if role is Role.ADMIN:
        reason = "AUTHORIZED_ADMIN"
    if role is Role.CUSTOMER:
        reason = "CUSTOMER_SCOPE_NOT_IMPLEMENTED"
    assert decision.reason_code == reason


@pytest.mark.parametrize("own,status,enabled,new_op,allowed,reason", (
    (True, VendorStatus.APPROVED, True, True, True, "AUTHORIZED_OWN_VENDOR"),
    (False, VendorStatus.APPROVED, True, True, False, "VENDOR_SCOPE_MISMATCH"),
    (True, VendorStatus.PENDING, True, True, False, "VENDOR_NOT_APPROVED"),
    (True, VendorStatus.REJECTED, True, True, False, "VENDOR_NOT_APPROVED"),
    (True, VendorStatus.SUSPENDED, True, True, False, "VENDOR_NOT_APPROVED"),
    (True, VendorStatus.BLACKLISTED, True, True, False, "VENDOR_NOT_APPROVED"),
    (True, VendorStatus.APPROVED, False, True, False, "VENDOR_OPERATION_DISABLED"),
    (True, VendorStatus.SUSPENDED, False, False, True, "AUTHORIZED_OWN_VENDOR"),
    (True, VendorStatus.BLACKLISTED, False, False, True, "AUTHORIZED_OWN_VENDOR"),
    (True, VendorStatus.APPROVED, False, False, True, "AUTHORIZED_OWN_VENDOR"),
))
def test_authenticated_vendor_scope(authenticated_principal, own, status, enabled, new_op, allowed, reason):
    principal = authenticated_principal(Role.VENDOR)
    decision = evaluate_role_scope(
        principal.role, operation_code=PERMISSION_CODE,
        permission_granted=True, device_granted=True,
        field_granted=True, is_own_vendor=own,
        vendor_status=status, vendor_operational_enabled=enabled,
        is_new_operation=new_op,
    )
    assert decision.allowed is allowed
    assert decision.reason_code == reason


@pytest.mark.parametrize("role", (Role.DRIVER, Role.TECHNICIAN))
@pytest.mark.parametrize("gas,service", (
    (True, False), (False, True), (False, False), (True, True),
))
def test_authenticated_worker_assignment(authenticated_principal, role, gas, service):
    principal = authenticated_principal(role)
    decision = evaluate_role_scope(
        principal.role, operation_code=PERMISSION_CODE,
        permission_granted=True, device_granted=True,
        field_granted=True, assigned_gas_task=gas,
        assigned_service_task=service,
    )
    allowed = gas if role is Role.DRIVER else service
    if role is Role.DRIVER:
        reason = "AUTHORIZED_ASSIGNED_GAS_TASK" if allowed else "GAS_TASK_NOT_ASSIGNED"
    else:
        reason = "AUTHORIZED_ASSIGNED_SERVICE_TASK" if allowed else "SERVICE_TASK_NOT_ASSIGNED"
    assert decision.allowed is allowed
    assert decision.reason_code == reason


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("field_access", (False, True))
def test_authenticated_exact_scope(authenticated_principal, role, field_access):
    snapshot = make_snapshot(authenticated_principal(role))
    args = dict(
        now=datetime.now(timezone.utc),
        current_revision=REVISION,
        permission_code=PERMISSION_CODE,
        device_id=DEVICE_ID,
    )
    if field_access:
        decision = authorize_device_field(snapshot, field_code=FIELD_CODE, **args)
        assert decision.field_code == FIELD_CODE
        expected = (
            "BUSINESS_IDENTITY_INELIGIBLE" if role in NON_OPERATIONAL_ROLES
            else "AUTHORIZED"
        )
    else:
        decision = evaluate_device_scope(snapshot, **args)
        expected = "AUTHORIZED_EXACT_DEVICE"
    assert decision.reason_code == expected
    assert decision.allowed is (expected != "BUSINESS_IDENTITY_INELIGIBLE")
    assert decision.user_id == USER_ID
    assert decision.device_id == DEVICE_ID


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("field_access,changed,value,reason", (
    (False, "permission_code", "DEVICE_WRITE", "PERMISSION_NOT_UNIQUE"),
    (False, "device_id", "TEST-002", "DEVICE_NOT_UNIQUE"),
    (True, "permission_code", "DEVICE_WRITE", "PERMISSION_NOT_GRANTED"),
    (True, "device_id", "TEST-002", "DEVICE_NOT_GRANTED"),
    (True, "field_code", "TANK_PRESSURE_READ", "FIELD_NOT_GRANTED"),
))
def test_authenticated_wrong_scope(authenticated_principal, role, field_access, changed, value, reason):
    snapshot = make_snapshot(authenticated_principal(role))
    args = dict(now=datetime.now(timezone.utc), current_revision=REVISION,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    if field_access:
        args["field_code"] = FIELD_CODE
    args[changed] = value
    evaluator = authorize_device_field if field_access else evaluate_device_scope
    decision = evaluator(snapshot, **args)
    assert decision.allowed is False
    if field_access and role in NON_OPERATIONAL_ROLES:
        reason = "BUSINESS_IDENTITY_INELIGIBLE"
    assert decision.reason_code == reason
    assert decision.user_id == USER_ID
    assert decision.device_id == args["device_id"]
    if field_access:
        assert decision.field_code == args["field_code"]


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("field_access,missing,reason", (
    (False, "permission", "PERMISSION_NOT_UNIQUE"),
    (False, "device", "DEVICE_NOT_UNIQUE"),
    (True, "permission", "PERMISSION_NOT_GRANTED"),
    (True, "device", "DEVICE_NOT_GRANTED"),
    (True, "field", "FIELD_NOT_GRANTED"),
))
def test_authenticated_missing_records(authenticated_principal, role, field_access, missing, reason):
    snapshot = make_snapshot(authenticated_principal(role))
    changes = {"fields": ()}
    if missing in ("permission", "device"):
        changes["devices"] = ()
    if missing == "permission":
        changes["permissions"] = ()
    snapshot = replace(snapshot, **changes)
    args = dict(now=datetime.now(timezone.utc), current_revision=REVISION,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    if field_access:
        args["field_code"] = FIELD_CODE
    evaluator = authorize_device_field if field_access else evaluate_device_scope
    decision = evaluator(snapshot, **args)
    assert decision.allowed is False
    if field_access and role in NON_OPERATIONAL_ROLES:
        reason = "BUSINESS_IDENTITY_INELIGIBLE"
    assert decision.reason_code == reason


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("field_access,collection,reason", (
    (False, "permissions", "PERMISSION_NOT_UNIQUE"),
    (False, "devices", "DEVICE_NOT_UNIQUE"),
    (True, "permissions", "PERMISSION_NOT_GRANTED"),
    (True, "devices", "DEVICE_NOT_GRANTED"),
    (True, "fields", "FIELD_NOT_GRANTED"),
))
def test_authenticated_revoked_grant(authenticated_principal, role, field_access, collection, reason):
    snapshot = make_snapshot(authenticated_principal(role))
    grant = getattr(snapshot, collection)[0]
    revoked = replace(grant, revoked_at=snapshot.captured_at)
    snapshot = replace(snapshot, **{collection: (revoked,)})
    args = dict(now=snapshot.captured_at, current_revision=REVISION,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    if field_access:
        args["field_code"] = FIELD_CODE
    evaluator = authorize_device_field if field_access else evaluate_device_scope
    decision = evaluator(snapshot, **args)
    assert decision.allowed is False
    if field_access and role in NON_OPERATIONAL_ROLES:
        reason = "BUSINESS_IDENTITY_INELIGIBLE"
    assert decision.reason_code == reason


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("field_access", (False, True))
@pytest.mark.parametrize("fault,reason", (
    ("exact_expiry", "PRINCIPAL_INELIGIBLE"),
    ("after_expiry", "PRINCIPAL_INELIGIBLE"),
    ("higher_revision", "STALE_SNAPSHOT_REVISION"),
    ("lower_revision", "STALE_SNAPSHOT_REVISION"),
))
def test_authenticated_session_boundary(authenticated_principal, role, field_access, fault, reason):
    snapshot = make_snapshot(authenticated_principal(role))
    expiry = snapshot.principal.session.expires_at
    now = {"exact_expiry": expiry, "after_expiry": expiry + timedelta(seconds=1)}.get(fault, snapshot.captured_at)
    revision = {"higher_revision": REVISION + 1, "lower_revision": REVISION - 1}.get(fault, REVISION)
    args = dict(now=now, current_revision=revision,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    if field_access:
        args["field_code"] = FIELD_CODE
    evaluator = authorize_device_field if field_access else evaluate_device_scope
    decision = evaluator(snapshot, **args)
    assert decision.allowed is False
    assert decision.reason_code == reason


@pytest.mark.parametrize("role", tuple(Role))
@pytest.mark.parametrize("field_access", (False, True))
def test_authenticated_revoked_session(authenticated_principal, role, field_access):
    snapshot = make_snapshot(authenticated_principal(role))
    session = replace(snapshot.principal.session, revoked_at=snapshot.captured_at)
    principal = replace(snapshot.principal, session=session)
    snapshot = replace(snapshot, principal=principal)
    args = dict(now=snapshot.captured_at, current_revision=REVISION,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    assert session.expires_at > args["now"]
    if field_access:
        args["field_code"] = FIELD_CODE
    evaluator = authorize_device_field if field_access else evaluate_device_scope
    decision = evaluator(snapshot, **args)
    assert decision.allowed is False
    assert decision.reason_code == "PRINCIPAL_INELIGIBLE"


@pytest.mark.parametrize("role", (Role.DRIVER, Role.TECHNICIAN))
@pytest.mark.parametrize("status", tuple(WorkerApprovalStatus))
def test_authenticated_worker_approval(authenticated_principal, role, status):
    snapshot = make_snapshot(authenticated_principal(role))
    worker = replace(snapshot.workers[0], approval_status=status)
    snapshot = replace(snapshot, workers=(worker,))
    decision = authorize_device_field(
        snapshot, now=snapshot.captured_at,
        current_revision=REVISION,
        permission_code=PERMISSION_CODE,
        device_id=DEVICE_ID, field_code=FIELD_CODE,
    )
    allowed = status is WorkerApprovalStatus.APPROVED
    assert decision.allowed is allowed
    assert decision.reason_code == (
        "AUTHORIZED" if allowed else "BUSINESS_IDENTITY_INELIGIBLE"
    )


@pytest.mark.parametrize("role", (Role.DRIVER, Role.TECHNICIAN))
@pytest.mark.parametrize("status", (*tuple(MembershipStatus), None))
def test_authenticated_membership_eligibility(authenticated_principal, role, status):
    snapshot = make_snapshot(authenticated_principal(role))
    ended = None if status in (MembershipStatus.ACTIVE, MembershipStatus.PENDING) else snapshot.captured_at
    memberships = () if status is None else (
        replace(snapshot.memberships[0], membership_status=status, ended_at=ended),
    )
    snapshot = replace(snapshot, memberships=memberships)
    decision = authorize_device_field(
        snapshot, now=snapshot.captured_at,
        current_revision=REVISION, permission_code=PERMISSION_CODE,
        device_id=DEVICE_ID, field_code=FIELD_CODE,
    )
    allowed = status is MembershipStatus.ACTIVE
    assert decision.allowed is allowed
    assert decision.reason_code == (
        "AUTHORIZED" if allowed else "BUSINESS_IDENTITY_INELIGIBLE"
    )


@pytest.mark.parametrize("role", (Role.DRIVER, Role.TECHNICIAN))
@pytest.mark.parametrize("fault", ("pending", "rejected", "suspended", "no_membership"))
def test_known_worker_policy_gap(authenticated_principal, role, fault):
    snapshot = make_snapshot(authenticated_principal(role))
    if fault == "no_membership":
        snapshot = replace(snapshot, memberships=())
    else:
        worker = replace(snapshot.workers[0],
                         approval_status=WorkerApprovalStatus(fault.upper()))
        snapshot = replace(snapshot, workers=(worker,))
    args = dict(now=snapshot.captured_at, current_revision=REVISION,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    device = evaluate_device_scope(snapshot, **args)
    field = authorize_device_field(snapshot, field_code=FIELD_CODE, **args)
    assert device.allowed is True
    assert device.reason_code == "AUTHORIZED_EXACT_DEVICE"
    assert field.allowed is False
    assert field.reason_code == "BUSINESS_IDENTITY_INELIGIBLE"


@pytest.mark.parametrize("missing", (None, "permission", "device", "field"))
def test_known_admin_grant_inconsistency(authenticated_principal, missing):
    snapshot = make_snapshot(authenticated_principal(Role.ADMIN))
    pg = missing != "permission"
    dg = pg and missing != "device"
    fg = dg and missing != "field"
    snapshot = replace(snapshot,
        permissions=snapshot.permissions if pg else (),
        devices=snapshot.devices if dg else (),
        fields=snapshot.fields if fg else ())
    role = evaluate_role_scope(snapshot.principal.role,
        operation_code=PERMISSION_CODE, permission_granted=pg,
        device_granted=dg, field_granted=fg)
    args = dict(now=snapshot.captured_at, current_revision=REVISION,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    device = evaluate_device_scope(snapshot, **args)
    field = authorize_device_field(snapshot, field_code=FIELD_CODE, **args)
    assert role.allowed is True
    assert role.reason_code == "AUTHORIZED_ADMIN"
    assert device.allowed is dg
    assert field.allowed is fg


@pytest.mark.parametrize("role", (Role.DRIVER, Role.TECHNICIAN))
@pytest.mark.parametrize("assigned", (False, True))
def test_known_task_assignment_gap(authenticated_principal, role, assigned):
    snapshot = make_snapshot(authenticated_principal(role))
    policy = evaluate_role_scope(snapshot.principal.role,
        operation_code=PERMISSION_CODE, permission_granted=True,
        device_granted=True, field_granted=True,
        assigned_gas_task=assigned and role is Role.DRIVER,
        assigned_service_task=assigned and role is Role.TECHNICIAN)
    args = dict(now=snapshot.captured_at, current_revision=REVISION,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    device = evaluate_device_scope(snapshot, **args)
    field = authorize_device_field(snapshot, field_code=FIELD_CODE, **args)
    assert policy.allowed is assigned
    if not assigned:
        assert policy.reason_code == (
            "GAS_TASK_NOT_ASSIGNED" if role is Role.DRIVER
            else "SERVICE_TASK_NOT_ASSIGNED")
    assert device.allowed is True
    assert device.reason_code == "AUTHORIZED_EXACT_DEVICE"
    assert field.allowed is True
    assert field.reason_code == "AUTHORIZED"


@pytest.mark.parametrize("status,enabled,reason", (
    (VendorStatus.APPROVED, True, "AUTHORIZED_OWN_VENDOR"),
    (VendorStatus.APPROVED, False, "VENDOR_OPERATION_DISABLED"),
    (VendorStatus.PENDING, False, "VENDOR_NOT_APPROVED"),
    (VendorStatus.REJECTED, False, "VENDOR_NOT_APPROVED"),
    (VendorStatus.SUSPENDED, False, "VENDOR_NOT_APPROVED"),
    (VendorStatus.BLACKLISTED, False, "VENDOR_NOT_APPROVED"),
))
def test_known_vendor_operational_gap(authenticated_principal, status, enabled, reason):
    snapshot = make_snapshot(authenticated_principal(Role.VENDOR))
    vendor = replace(snapshot.vendors[0], status=status, operational_enabled=enabled)
    snapshot = replace(snapshot, vendors=(vendor,))
    policy = evaluate_role_scope(snapshot.principal.role,
        operation_code=PERMISSION_CODE, permission_granted=True,
        device_granted=True, field_granted=True, is_own_vendor=True,
        vendor_status=status, vendor_operational_enabled=enabled,
        is_new_operation=True)
    args = dict(now=snapshot.captured_at, current_revision=REVISION,
                permission_code=PERMISSION_CODE, device_id=DEVICE_ID)
    device = evaluate_device_scope(snapshot, **args)
    field = authorize_device_field(snapshot, field_code=FIELD_CODE, **args)
    assert policy.allowed is (status is VendorStatus.APPROVED and enabled)
    assert policy.reason_code == reason
    assert device.allowed is True
    assert device.reason_code == "AUTHORIZED_EXACT_DEVICE"
    assert field.allowed is True
    assert field.reason_code == "AUTHORIZED"
