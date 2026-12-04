
"""Offline GETMAN device-level authorization policy."""

from dataclasses import dataclass

from services.authorization_models_candidate import (
    AuthorizationSnapshot,
    PermissionGrant,
    DeviceGrant,
    is_principal_eligible,
    _as_utc,
)


@dataclass(frozen=True, slots=True)
class DeviceScopeDecision:
    allowed: bool
    reason_code: str
    user_id: int
    device_id: str


def _deny(reason, user_id, device_id):
    return DeviceScopeDecision(
        False, reason, user_id, device_id
    )


def _active(grant, now):
    if grant.granted_at is None:
        return False

    if _as_utc(grant.granted_at, "granted_at") > now:
        return False

    if grant.revoked_at is not None:
        if _as_utc(grant.revoked_at, "revoked_at") <= now:
            return False

    return True


def evaluate_device_scope(
    snapshot,
    *,
    now,
    current_revision,
    permission_code,
    device_id,
):
    """Evaluate exact permission and device grant relationships."""

    if type(snapshot) is not AuthorizationSnapshot:
        return _deny("INVALID_SNAPSHOT", 0, "")

    user_id = snapshot.principal.user_id

    if type(device_id) is not str or not device_id.strip():
        return _deny("INVALID_DEVICE_ID", user_id, "")

    if device_id != device_id.strip():
        return _deny("INVALID_DEVICE_ID", user_id, device_id)

    if type(permission_code) is not str or not permission_code.strip():
        return _deny("INVALID_PERMISSION_CODE", user_id, device_id)

    if permission_code != permission_code.strip():
        return _deny("INVALID_PERMISSION_CODE", user_id, device_id)

    try:
        now_utc = _as_utc(now, "now")
        captured = _as_utc(snapshot.captured_at, "captured_at")

        if type(current_revision) is not int or current_revision < 1:
            return _deny(
                "INVALID_CURRENT_REVISION", user_id, device_id
            )

        if snapshot.authorization_revision != current_revision:
            return _deny(
                "STALE_SNAPSHOT_REVISION", user_id, device_id
            )

        if captured > now_utc:
            return _deny("FUTURE_SNAPSHOT", user_id, device_id)

        if not is_principal_eligible(
            snapshot.principal, now, current_revision
        ):
            return _deny("PRINCIPAL_INELIGIBLE", user_id, device_id)

        snapshot.__post_init__()

        permissions = [
            grant for grant in snapshot.permissions
            if type(grant) is PermissionGrant
            and grant.user_id == user_id
            and grant.permission_code == permission_code
            and _active(grant, now_utc)
        ]

        if len(permissions) != 1:
            return _deny(
                "PERMISSION_NOT_UNIQUE", user_id, device_id
            )

        permission = permissions[0]

        devices = [
            grant for grant in snapshot.devices
            if type(grant) is DeviceGrant
            and grant.permission_grant_id == permission.grant_id
            and grant.user_id == user_id
            and grant.device_id == device_id
            and _active(grant, now_utc)
        ]

        if len(devices) != 1:
            return _deny(
                "DEVICE_NOT_UNIQUE", user_id, device_id
            )

        return DeviceScopeDecision(
            True,
            "AUTHORIZED_EXACT_DEVICE",
            user_id,
            device_id,
        )

    except (ValueError, TypeError, AttributeError):
        return _deny(
            "INVALID_AUTHORIZATION_DATA", user_id, device_id
        )
