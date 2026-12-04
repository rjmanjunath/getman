
"""Offline, fail-closed GETMAN resource authorization evaluator."""

from dataclasses import dataclass
from datetime import datetime

from services.authorization_models_candidate import (
    AccountStatus,
    AuthorizationSnapshot,
    DeviceGrant,
    FieldGrant,
    MembershipStatus,
    PermissionGrant,
    Role,
    WorkerApprovalStatus,
    WorkerType,
    is_principal_eligible,
    _as_utc,
)


@dataclass(frozen=True, slots=True)
class AuthorizationDecision:
    allowed: bool
    reason_code: str
    user_id: int
    device_id: str
    field_code: str


def _deny(reason, user_id, device_id, field_code):
    return AuthorizationDecision(
        False, reason, user_id, device_id, field_code
    )


def _grant_active(grant, now):
    """Check the effective interval of an individual grant."""
    if grant.granted_at is None:
        return False

    if _as_utc(grant.granted_at, "granted_at") > now:
        return False

    if grant.revoked_at is not None:
        if _as_utc(grant.revoked_at, "revoked_at") <= now:
            return False

    return True


def _business_identity_eligible(snapshot):
    """Validate role-specific business identity, not task availability."""
    principal = snapshot.principal

    if principal.role is Role.VENDOR:
        return any(
            vendor.owner_user_id == principal.user_id
            for vendor in snapshot.vendors
        )

    if principal.role in (Role.DRIVER, Role.TECHNICIAN):
        expected = (
            WorkerType.DRIVER
            if principal.role is Role.DRIVER
            else WorkerType.TECHNICIAN
        )

        workers = [
            worker for worker in snapshot.workers
            if worker.user_id == principal.user_id
            and worker.worker_type is expected
            and worker.approval_status is WorkerApprovalStatus.APPROVED
        ]

        if len(workers) != 1:
            return False

        worker = workers[0]

        return any(
            membership.worker_id == worker.worker_id
            and membership.membership_status is MembershipStatus.ACTIVE
            and _as_utc(membership.joined_at, "joined_at")
                <= _as_utc(snapshot.captured_at, "captured_at")
            and any(
                vendor.vendor_id == membership.vendor_id
                for vendor in snapshot.vendors
            )
            for membership in snapshot.memberships
        )

    return principal.role in (Role.ADMIN, Role.SUBADMIN)


def authorize_device_field(
    snapshot,
    *,
    now,
    current_revision,
    permission_code,
    device_id,
    field_code,
):
    """Authorize one exact device field using trusted server inputs."""

    if type(snapshot) is not AuthorizationSnapshot:
        return _deny("INVALID_SNAPSHOT", 0, "", "")

    principal = snapshot.principal
    user_id = principal.user_id

    if type(device_id) is not str or not device_id.strip():
        return _deny("INVALID_DEVICE_ID", user_id, "", "")

    if type(field_code) is not str or not field_code.strip():
        return _deny("INVALID_FIELD_CODE", user_id, device_id, "")

    if type(permission_code) is not str or not permission_code.strip():
        return _deny("INVALID_PERMISSION_CODE", user_id, device_id, field_code)

    try:
        now_utc = _as_utc(now, "now")
        captured = _as_utc(snapshot.captured_at, "captured_at")

        if type(current_revision) is not int or current_revision < 1:
            return _deny(
                "INVALID_CURRENT_REVISION",
                user_id, device_id, field_code
            )

        if snapshot.authorization_revision != current_revision:
            return _deny(
                "STALE_SNAPSHOT_REVISION",
                user_id, device_id, field_code
            )

        if captured > now_utc:
            return _deny(
                "FUTURE_SNAPSHOT",
                user_id, device_id, field_code
            )

        if not is_principal_eligible(
            principal, now, current_revision
        ):
            return _deny(
                "PRINCIPAL_INELIGIBLE",
                user_id, device_id, field_code
            )

        if not _business_identity_eligible(snapshot):
            return _deny(
                "BUSINESS_IDENTITY_INELIGIBLE",
                user_id, device_id, field_code
            )

        permissions = [
            grant for grant in snapshot.permissions
            if type(grant) is PermissionGrant
            and grant.user_id == user_id
            and grant.permission_code == permission_code
            and _grant_active(grant, now_utc)
        ]

        if len(permissions) != 1:
            return _deny(
                "PERMISSION_NOT_GRANTED",
                user_id, device_id, field_code
            )

        permission = permissions[0]

        devices = [
            grant for grant in snapshot.devices
            if type(grant) is DeviceGrant
            and grant.permission_grant_id == permission.grant_id
            and grant.user_id == user_id
            and grant.device_id == device_id
            and _grant_active(grant, now_utc)
        ]

        if len(devices) != 1:
            return _deny(
                "DEVICE_NOT_GRANTED",
                user_id, device_id, field_code
            )

        device = devices[0]

        fields = [
            grant for grant in snapshot.fields
            if type(grant) is FieldGrant
            and grant.device_grant_id == device.grant_id
            and grant.user_id == user_id
            and grant.device_id == device_id
            and grant.field_code == field_code
            and _grant_active(grant, now_utc)
        ]

        if len(fields) != 1:
            return _deny(
                "FIELD_NOT_GRANTED",
                user_id, device_id, field_code
            )

        return AuthorizationDecision(
            True,
            "AUTHORIZED",
            user_id,
            device_id,
            field_code,
        )

    except (ValueError, TypeError, AttributeError):
        return _deny(
            "INVALID_AUTHORIZATION_DATA",
            user_id, device_id, field_code
        )
