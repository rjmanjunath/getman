"""Offline GETMAN authorization model candidate."""
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

class Role(StrEnum):
    SUPER_ADMIN = "SUPER_ADMIN"
    ADMIN = "ADMIN"
    SUBADMIN = "SUBADMIN"
    VENDOR = "VENDOR"
    DRIVER = "DRIVER"
    TECHNICIAN = "TECHNICIAN"
    CUSTOMER = "CUSTOMER"


class AccountStatus(StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DISABLED = "DISABLED"


class VendorStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"
    BLACKLISTED = "BLACKLISTED"


class VendorType(StrEnum):
    GAS_FILLING = "GAS_FILLING"
    FIELD_SERVICE = "FIELD_SERVICE"
    BOTH = "BOTH"


class WorkerType(StrEnum):
    DRIVER = "DRIVER"
    TECHNICIAN = "TECHNICIAN"


class WorkerApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"


class WorkerAvailabilityStatus(StrEnum):
    OFFLINE = "OFFLINE"
    AVAILABLE = "AVAILABLE"
    BUSY = "BUSY"


class MembershipStatus(StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    REMOVED = "REMOVED"



def _require_id(value, name):
    if type(value) is not int or value <= 0:
        raise ValueError(f"{name}: positive integer required")

def _require_text(value, name, max_length):
    if (type(value) is not str or not value
            or value != value.strip()
            or len(value) > max_length
            or not value.isprintable()):
        raise ValueError(f"{name}: invalid text")

def _require_enum(value, enum_type, name):
    if type(value) is not enum_type:
        raise ValueError(f"{name}: invalid enumeration")

def _require_timestamp(value, name):
    if (type(value) is not datetime
            or value.tzinfo is None
            or value.utcoffset() is None):
        raise ValueError(f"{name}: aware datetime required")

def _require_bool(value, name):
    if type(value) is not bool:
        raise ValueError(f"{name}: boolean required")


@dataclass(frozen=True, slots=True)
class SessionContext:
    session_id: str
    user_id: int
    issued_at: datetime
    expires_at: datetime
    last_activity_at: datetime
    authorization_revision: int
    revoked_at: datetime | None = None

    def __post_init__(self):
        _require_text(self.session_id, "session_id", 128)
        _require_id(self.user_id, "user_id")
        _require_id(self.authorization_revision, "authorization_revision")
        for name in ("issued_at", "expires_at", "last_activity_at"):
            _require_timestamp(getattr(self, name), name)
        if not _as_utc(self.issued_at, 'self.issued_at') <= _as_utc(self.last_activity_at, 'self.last_activity_at') < _as_utc(self.expires_at, 'self.expires_at'):
            raise ValueError("Invalid session chronology")
        if self.revoked_at is not None:
            _require_timestamp(self.revoked_at, "revoked_at")
            if _as_utc(self.revoked_at, 'self.revoked_at') < _as_utc(self.last_activity_at, 'self.last_activity_at'):
                raise ValueError("Invalid revocation chronology")


def is_session_eligible(session, now, current_revision):
    """Check session eligibility using trusted server inputs."""
    if type(session) is not SessionContext:
        return False
    try:
        _require_timestamp(now, "now")
        _require_id(current_revision, "current_revision")
        return (
            session.revoked_at is None
            and session.authorization_revision == current_revision
            and _as_utc(session.issued_at, 'session.issued_at') <= _as_utc(session.last_activity_at, 'session.last_activity_at')
            and _as_utc(session.last_activity_at, 'session.last_activity_at') <= _as_utc(now, 'now')
            and _as_utc(now, 'now') < _as_utc(session.expires_at, 'session.expires_at')
        )
    except Exception:
        return False


@dataclass(frozen=True, slots=True)
class AuthorizationPrincipal:
    user_id: int
    subject: str
    role: Role
    account_status: AccountStatus
    session: SessionContext

    def __post_init__(self):
        _require_id(self.user_id, "user_id")
        _require_text(self.subject, "subject", 150)
        _require_enum(self.role, Role, "role")
        _require_enum(self.account_status, AccountStatus, "account_status")
        if type(self.session) is not SessionContext:
            raise ValueError("Invalid session context")
        if self.user_id != self.session.user_id:
            raise ValueError("Principal and session identity mismatch")


def is_principal_eligible(principal, now, current_revision):
    """Check account and session eligibility before authorization."""
    if type(principal) is not AuthorizationPrincipal:
        return False
    try:
        principal.__post_init__()
        if principal.account_status is not AccountStatus.ACTIVE:
            return False
        principal.session.__post_init__()
        return is_session_eligible(
            principal.session, now, current_revision
        )
    except Exception:
        return False


@dataclass(frozen=True, slots=True)
class VendorContext:
    vendor_id: int
    owner_user_id: int
    vendor_type: VendorType
    status: VendorStatus
    operational_enabled: bool

    def __post_init__(self):
        _require_id(self.vendor_id, "vendor_id")
        _require_id(self.owner_user_id, "owner_user_id")
        _require_enum(self.vendor_type, VendorType, "vendor_type")
        _require_enum(self.status, VendorStatus, "status")
        _require_bool(self.operational_enabled, "operational_enabled")


@dataclass(frozen=True, slots=True)
class WorkerContext:
    worker_id: int
    user_id: int
    worker_type: WorkerType
    approval_status: WorkerApprovalStatus
    availability_status: WorkerAvailabilityStatus

    def __post_init__(self):
        _require_id(self.worker_id, "worker_id")
        _require_id(self.user_id, "user_id")
        _require_enum(self.worker_type, WorkerType, "worker_type")
        _require_enum(self.approval_status, WorkerApprovalStatus,
                      "approval_status")
        _require_enum(self.availability_status, WorkerAvailabilityStatus,
                      "availability_status")


@dataclass(frozen=True, slots=True)
class MembershipContext:
    membership_id: int
    vendor_id: int
    worker_id: int
    membership_status: MembershipStatus
    joined_at: datetime
    ended_at: datetime | None = None

    def __post_init__(self):
        for name in ("membership_id", "vendor_id", "worker_id"):
            _require_id(getattr(self, name), name)
        _require_enum(self.membership_status, MembershipStatus,
                      "membership_status")
        _require_timestamp(self.joined_at, "joined_at")
        if self.ended_at is not None:
            _require_timestamp(self.ended_at, "ended_at")
            if _as_utc(self.ended_at, 'self.ended_at') < _as_utc(self.joined_at, 'self.joined_at'):
                raise ValueError("Invalid membership chronology")
        open_status = self.membership_status in (
            MembershipStatus.PENDING, MembershipStatus.ACTIVE)
        if open_status != (self.ended_at is None):
            raise ValueError("Inconsistent membership termination")


@dataclass(frozen=True, slots=True)
class PermissionGrant:
    grant_id: int
    user_id: int
    permission_code: str
    granted_by_admin_id: int
    granted_at: datetime
    revoked_at: datetime | None = None

    def __post_init__(self):
        for name in ("grant_id", "user_id", "granted_by_admin_id"):
            _require_id(getattr(self, name), name)
        _require_text(self.permission_code, "permission_code", 100)
        if self.user_id == self.granted_by_admin_id:
            raise ValueError("Self-delegation is prohibited")
        _require_timestamp(self.granted_at, "granted_at")
        if self.revoked_at is not None:
            _require_timestamp(self.revoked_at, "revoked_at")
            if _as_utc(self.revoked_at, 'self.revoked_at') < _as_utc(self.granted_at, 'self.granted_at'):
                raise ValueError("Invalid grant chronology")


@dataclass(frozen=True, slots=True)
class DeviceGrant:
    grant_id: int
    permission_grant_id: int
    user_id: int
    device_id: str
    granted_by_admin_id: int
    granted_at: datetime
    revoked_at: datetime | None = None

    def __post_init__(self):
        for name in ("grant_id", "permission_grant_id",
                     "user_id", "granted_by_admin_id"):
            _require_id(getattr(self, name), name)
        _require_text(self.device_id, "device_id", 45)
        if self.user_id == self.granted_by_admin_id:
            raise ValueError("Self-delegation is prohibited")
        _require_timestamp(self.granted_at, "granted_at")
        if self.revoked_at is not None:
            _require_timestamp(self.revoked_at, "revoked_at")
            if _as_utc(self.revoked_at, 'self.revoked_at') < _as_utc(self.granted_at, 'self.granted_at'):
                raise ValueError("Invalid grant chronology")


@dataclass(frozen=True, slots=True)
class FieldGrant:
    grant_id: int
    device_grant_id: int
    user_id: int
    device_id: str
    field_code: str
    granted_by_admin_id: int
    granted_at: datetime
    revoked_at: datetime | None = None

    def __post_init__(self):
        for name in ("grant_id", "device_grant_id",
                     "user_id", "granted_by_admin_id"):
            _require_id(getattr(self, name), name)
        _require_text(self.device_id, "device_id", 45)
        _require_text(self.field_code, "field_code", 100)
        if self.user_id == self.granted_by_admin_id:
            raise ValueError("Self-delegation is prohibited")
        _require_timestamp(self.granted_at, "granted_at")
        if self.revoked_at is not None:
            _require_timestamp(self.revoked_at, "revoked_at")
            if _as_utc(self.revoked_at, 'self.revoked_at') < _as_utc(self.granted_at, 'self.granted_at'):
                raise ValueError("Invalid grant chronology")


def _require_unique_records(records, record_type, id_field, name):
    """Validate an immutable collection of authorization records."""
    if type(records) is not tuple:
        raise ValueError(f"{name}: tuple required")
    seen = set()
    for record in records:
        if type(record) is not record_type:
            raise ValueError(f"{name}: invalid record type")
        record.__post_init__()
        record_id = getattr(record, id_field)
        _require_id(record_id, id_field)
        if record_id in seen:
            raise ValueError(f"{name}: duplicate record identifier")
        seen.add(record_id)


def _require_grant_relationship(child, parent):
    """Validate the structural relationship between two grants."""
    if parent is None:
        raise ValueError("Missing parent grant")
    if child.user_id != parent.user_id:
        raise ValueError("Grant recipient mismatch")
    if _as_utc(child.granted_at, 'child.granted_at') < _as_utc(parent.granted_at, 'parent.granted_at'):
        raise ValueError("Child grant predates parent grant")
    if (parent.revoked_at is not None
            and _as_utc(child.granted_at, 'child.granted_at') >= _as_utc(parent.revoked_at, 'parent.revoked_at')):
        raise ValueError("Child grant issued after parent revocation")


def _require_permission_device_consistency(user_id, permissions, devices):
    _require_id(user_id, "user_id")
    _require_unique_records(permissions, PermissionGrant,
                            "grant_id", "permissions")
    _require_unique_records(devices, DeviceGrant, "grant_id", "devices")
    parents = {grant.grant_id: grant for grant in permissions}
    seen_permissions, seen_devices = set(), set()
    for grant in permissions:
        if grant.user_id != user_id:
            raise ValueError("Permission recipient mismatch")
        if grant.revoked_at is None:
            if grant.permission_code in seen_permissions:
                raise ValueError("Duplicate unrevoked permission")
            seen_permissions.add(grant.permission_code)
    for grant in devices:
        if grant.user_id != user_id:
            raise ValueError("Device grant recipient mismatch")
        parent = parents.get(grant.permission_grant_id)
        _require_grant_relationship(grant, parent)
        key = (grant.permission_grant_id, grant.device_id)
        if grant.revoked_at is None:
            if key in seen_devices:
                raise ValueError("Duplicate unrevoked device grant")
            seen_devices.add(key)


def _require_field_grant_consistency(user_id, permissions, devices, fields):
    _require_permission_device_consistency(user_id, permissions, devices)
    _require_unique_records(fields, FieldGrant, "grant_id", "fields")
    parents = {grant.grant_id: grant for grant in devices}
    seen_fields = set()
    for grant in fields:
        if grant.user_id != user_id:
            raise ValueError("Field grant recipient mismatch")
        parent = parents.get(grant.device_grant_id)
        _require_grant_relationship(grant, parent)
        if grant.device_id != parent.device_id:
            raise ValueError("Field grant device mismatch")
        key = (grant.device_grant_id, grant.field_code)
        if grant.revoked_at is None:
            if key in seen_fields:
                raise ValueError("Duplicate unrevoked field grant")
            seen_fields.add(key)


def _require_membership_consistency(vendors, workers, memberships):
    _require_unique_records(vendors, VendorContext, "vendor_id", "vendors")
    _require_unique_records(workers, WorkerContext, "worker_id", "workers")
    _require_unique_records(memberships, MembershipContext,
                            "membership_id", "memberships")
    vendor_ids = {vendor.vendor_id for vendor in vendors}
    worker_ids = {worker.worker_id for worker in workers}
    active_workers = set()
    for membership in memberships:
        if membership.vendor_id not in vendor_ids:
            raise ValueError("Membership vendor missing")
        if membership.worker_id not in worker_ids:
            raise ValueError("Membership worker missing")
        if membership.membership_status is MembershipStatus.ACTIVE:
            if membership.worker_id in active_workers:
                raise ValueError("Multiple active vendor memberships")
            active_workers.add(membership.worker_id)


def _require_principal_business_consistency(principal, vendors, workers):
    if type(principal) is not AuthorizationPrincipal:
        raise ValueError("Invalid authorization principal")
    principal.__post_init__()
    principal.session.__post_init__()
    worker_users = {worker.user_id for worker in workers}
    if len(worker_users) != len(workers):
        raise ValueError("Duplicate worker account identity")
    if principal.role is Role.VENDOR:
        if not any(v.owner_user_id == principal.user_id for v in vendors):
            raise ValueError("Vendor identity missing")
    elif principal.role in (Role.DRIVER, Role.TECHNICIAN):
        expected = (WorkerType.DRIVER if principal.role is Role.DRIVER
                    else WorkerType.TECHNICIAN)
        matches = [w for w in workers if w.user_id == principal.user_id]
        if len(matches) != 1 or matches[0].worker_type is not expected:
            raise ValueError("Worker identity or role mismatch")


@dataclass(frozen=True, slots=True)
class AuthorizationSnapshot:
    principal: AuthorizationPrincipal
    captured_at: datetime
    authorization_revision: int
    vendors: tuple[VendorContext, ...] = ()
    workers: tuple[WorkerContext, ...] = ()
    memberships: tuple[MembershipContext, ...] = ()
    permissions: tuple[PermissionGrant, ...] = ()
    devices: tuple[DeviceGrant, ...] = ()
    fields: tuple[FieldGrant, ...] = ()

    def __post_init__(self):
        _require_timestamp(self.captured_at, "captured_at")
        _require_id(self.authorization_revision, "authorization_revision")
        _require_membership_consistency(
            self.vendors, self.workers, self.memberships)
        _require_principal_business_consistency(
            self.principal, self.vendors, self.workers)
        if self.authorization_revision != self.principal.session.authorization_revision:
            raise ValueError("Authorization revision mismatch")
        _require_field_grant_consistency(
            self.principal.user_id, self.permissions,
            self.devices, self.fields)
        _require_snapshot_temporal_consistency(self)


def _as_utc(value, name):
    """Normalize a validated authorization timestamp to UTC."""
    from datetime import timezone

    _require_timestamp(value, name)
    return value.astimezone(timezone.utc)


def _require_snapshot_record_time(value, captured_at, name):
    """Reject records originating after snapshot capture."""
    if _as_utc(value, name) > _as_utc(captured_at, "captured_at"):
        raise ValueError(f"{name}: record timestamp after snapshot capture")


def _require_snapshot_grant_times(grants, captured_at):
    for grant in grants:
        _require_snapshot_record_time(
            grant.granted_at, captured_at, "granted_at")
        if grant.revoked_at is not None:
            _require_snapshot_record_time(
                grant.revoked_at, captured_at, "revoked_at")


def _require_snapshot_session_times(session, captured_at):
    for name in ("issued_at", "last_activity_at", "revoked_at"):
        value = getattr(session, name)
        if name == "revoked_at" and value is None:
            continue
        _require_snapshot_record_time(value, captured_at, name)


def _require_snapshot_membership_times(memberships, captured_at):
    for membership in memberships:
        _require_snapshot_record_time(
            membership.joined_at, captured_at, "joined_at")
        if membership.ended_at is not None:
            _require_snapshot_record_time(
                membership.ended_at, captured_at, "ended_at")


def _require_snapshot_temporal_consistency(snapshot):
    """Validate recorded event times against snapshot capture."""
    captured_at = _as_utc(snapshot.captured_at, "captured_at")
    _require_snapshot_session_times(
        snapshot.principal.session, captured_at)
    _require_snapshot_membership_times(
        snapshot.memberships, captured_at)
    for grants in (snapshot.permissions,
                   snapshot.devices, snapshot.fields):
        _require_snapshot_grant_times(grants, captured_at)

