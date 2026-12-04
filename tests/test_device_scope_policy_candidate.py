
import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from services.authorization_models_candidate import (
    Role, AccountStatus, SessionContext, AuthorizationPrincipal,
    AuthorizationSnapshot, PermissionGrant, DeviceGrant,
)

from services.device_scope_policy_candidate import evaluate_device_scope


NOW = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)


def make_snapshot(
    permission_revoked=None,
    device_revoked=None,
    device_id="DUBAI-001",
    revision=1,
    extra_devices=(),
    extra_permissions=(),
):
    session = SessionContext(
        session_id="device-test-session",
        user_id=1,
        issued_at=NOW - timedelta(hours=3),
        expires_at=NOW + timedelta(hours=3),
        last_activity_at=NOW - timedelta(minutes=5),
        authorization_revision=1,
    )

    principal = AuthorizationPrincipal(
        user_id=1,
        subject="test-admin",
        role=Role.ADMIN,
        account_status=AccountStatus.ACTIVE,
        session=session,
    )

    permission = PermissionGrant(
        grant_id=10,
        user_id=1,
        permission_code="DEVICE_READ",
        granted_by_admin_id=99,
        granted_at=NOW - timedelta(hours=2),
        revoked_at=permission_revoked,
    )

    device = DeviceGrant(
        grant_id=20,
        permission_grant_id=10,
        user_id=1,
        device_id=device_id,
        granted_by_admin_id=99,
        granted_at=NOW - timedelta(hours=1),
        revoked_at=device_revoked,
    )

    return AuthorizationSnapshot(
        principal=principal,
        captured_at=NOW,
        authorization_revision=revision,
        permissions=(permission,) + extra_permissions,
        devices=(device,) + extra_devices,
    )


class DeviceScopeTests(unittest.TestCase):

    def evaluate(self, snapshot, **kwargs):
        defaults = dict(
            now=NOW,
            current_revision=1,
            permission_code="DEVICE_READ",
            device_id="DUBAI-001",
        )
        defaults.update(kwargs)
        return evaluate_device_scope(snapshot, **defaults)

    def test_01_exact_device_authorized(self):
        self.assertTrue(
            self.evaluate(make_snapshot()).allowed
        )

    def test_02_other_device_denied(self):
        self.assertFalse(
            self.evaluate(
                make_snapshot(), device_id="DUBAI-002"
            ).allowed
        )

    def test_03_other_permission_denied(self):
        self.assertFalse(
            self.evaluate(
                make_snapshot(), permission_code="DEVICE_WRITE"
            ).allowed
        )

    def test_04_revoked_permission_denied(self):
        self.assertFalse(
            self.evaluate(
                make_snapshot(permission_revoked=NOW)
            ).allowed
        )

    def test_05_revoked_device_denied(self):
        self.assertFalse(
            self.evaluate(
                make_snapshot(device_revoked=NOW)
            ).allowed
        )

    def test_06_duplicate_active_device_rejected_at_snapshot_boundary(self):
        duplicate = DeviceGrant(
            grant_id=21,
            permission_grant_id=10,
            user_id=1,
            device_id="DUBAI-001",
            granted_by_admin_id=99,
            granted_at=NOW - timedelta(minutes=30),
        )
        with self.assertRaisesRegex(
            ValueError, "Duplicate unrevoked device grant"
        ):
            make_snapshot(extra_devices=(duplicate,))

    def test_07_stale_revision_denied(self):
        self.assertFalse(
            self.evaluate(
                make_snapshot(), current_revision=2
            ).allowed
        )

    def test_08_expired_session_denied(self):
        snapshot = make_snapshot()
        expired_session = SessionContext(
            session_id="expired-session",
            user_id=1,
            issued_at=NOW - timedelta(hours=3),
            expires_at=NOW,
            last_activity_at=NOW - timedelta(minutes=5),
            authorization_revision=1,
        )
        expired_principal = AuthorizationPrincipal(
            user_id=1,
            subject="test-admin",
            role=Role.ADMIN,
            account_status=AccountStatus.ACTIVE,
            session=expired_session,
        )
        snapshot = AuthorizationSnapshot(
            principal=expired_principal,
            captured_at=NOW,
            authorization_revision=1,
            permissions=snapshot.permissions,
            devices=snapshot.devices,
        )
        self.assertFalse(self.evaluate(snapshot).allowed)

    def test_09_dubai_timezone(self):
        dubai_now = NOW.astimezone(ZoneInfo("Asia/Dubai"))
        self.assertTrue(
            self.evaluate(make_snapshot(), now=dubai_now).allowed
        )

    def test_10_india_timezone(self):
        india_now = NOW.astimezone(ZoneInfo("Asia/Kolkata"))
        self.assertTrue(
            self.evaluate(make_snapshot(), now=india_now).allowed
        )

    def test_11_invalid_device_id(self):
        self.assertFalse(
            self.evaluate(make_snapshot(), device_id="").allowed
        )

    def test_12_invalid_revision(self):
        self.assertFalse(
            self.evaluate(make_snapshot(), current_revision=0).allowed
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
