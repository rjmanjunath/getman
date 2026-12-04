
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from services.authorization_models_candidate import (
    Role, AccountStatus, SessionContext,
    AuthorizationPrincipal, AuthorizationSnapshot,
    VendorContext, VendorType, VendorStatus,
    WorkerContext, WorkerType,
    WorkerApprovalStatus, WorkerAvailabilityStatus,
    MembershipContext, MembershipStatus,
    PermissionGrant, DeviceGrant, FieldGrant,
)

CAPTURE = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)


def make_fixture(
    captured=CAPTURE,
    session=None,
    membership=None,
    permission=None,
    device=None,
    field=None,
):
    session = session or SessionContext(
        session_id="test-session",
        user_id=1,
        issued_at=CAPTURE - timedelta(hours=3),
        last_activity_at=CAPTURE - timedelta(hours=1),
        expires_at=CAPTURE + timedelta(hours=1),
        authorization_revision=1,
    )

    principal = AuthorizationPrincipal(
        user_id=1,
        subject="synthetic-admin",
        role=Role.ADMIN,
        account_status=AccountStatus.ACTIVE,
        session=session,
    )

    vendor = VendorContext(
        vendor_id=10,
        owner_user_id=1,
        vendor_type=VendorType.BOTH,
        status=VendorStatus.APPROVED,
        operational_enabled=True,
    )

    worker = WorkerContext(
        worker_id=20,
        user_id=21,
        worker_type=WorkerType.DRIVER,
        approval_status=WorkerApprovalStatus.APPROVED,
        availability_status=WorkerAvailabilityStatus.AVAILABLE,
    )

    membership = membership or MembershipContext(
        membership_id=30,
        vendor_id=10,
        worker_id=20,
        membership_status=MembershipStatus.ACTIVE,
        joined_at=CAPTURE - timedelta(days=1),
    )

    permission = permission or PermissionGrant(
        grant_id=40,
        user_id=1,
        permission_code="DEVICE_READ",
        granted_by_admin_id=99,
        granted_at=CAPTURE - timedelta(hours=3),
    )

    device = device or DeviceGrant(
        grant_id=50,
        permission_grant_id=40,
        user_id=1,
        device_id="TEST-001",
        granted_by_admin_id=99,
        granted_at=CAPTURE - timedelta(hours=2),
    )

    field = field or FieldGrant(
        grant_id=60,
        device_grant_id=50,
        user_id=1,
        device_id="TEST-001",
        field_code="GAS_LEVEL_READ",
        granted_by_admin_id=99,
        granted_at=CAPTURE - timedelta(hours=1),
    )

    return AuthorizationSnapshot(
        principal=principal,
        captured_at=captured,
        authorization_revision=1,
        vendors=(vendor,),
        workers=(worker,),
        memberships=(membership,),
        permissions=(permission,),
        devices=(device,),
        fields=(field,),
    )


class SnapshotTemporalTests(unittest.TestCase):

    def assert_temporal_rejection(self, **kwargs):
        with self.assertRaisesRegex(
            ValueError, "record timestamp after snapshot capture"
        ):
            make_fixture(**kwargs)

    def test_01_valid_snapshot(self):
        snapshot = make_fixture()
        self.assertEqual(snapshot.authorization_revision, 1)

    def test_02_future_session_issuance(self):
        session = SessionContext(
            session_id="future-issued",
            user_id=1,
            issued_at=CAPTURE + timedelta(minutes=1),
            last_activity_at=CAPTURE + timedelta(minutes=2),
            expires_at=CAPTURE + timedelta(hours=2),
            authorization_revision=1,
        )
        self.assert_temporal_rejection(session=session)

    def test_03_future_session_activity(self):
        session = SessionContext(
            session_id="future-activity",
            user_id=1,
            issued_at=CAPTURE - timedelta(hours=1),
            last_activity_at=CAPTURE + timedelta(minutes=1),
            expires_at=CAPTURE + timedelta(hours=2),
            authorization_revision=1,
        )
        self.assert_temporal_rejection(session=session)

    def test_04_future_session_revocation(self):
        session = SessionContext(
            session_id="future-revocation",
            user_id=1,
            issued_at=CAPTURE - timedelta(hours=2),
            last_activity_at=CAPTURE - timedelta(hours=1),
            expires_at=CAPTURE + timedelta(hours=2),
            authorization_revision=1,
            revoked_at=CAPTURE + timedelta(minutes=1),
        )
        self.assert_temporal_rejection(session=session)

    def test_05_future_membership_join(self):
        membership = MembershipContext(
            30, 10, 20, MembershipStatus.ACTIVE,
            CAPTURE + timedelta(minutes=1),
        )
        self.assert_temporal_rejection(membership=membership)

    def test_06_future_membership_termination(self):
        membership = MembershipContext(
            30, 10, 20, MembershipStatus.REMOVED,
            CAPTURE - timedelta(days=1),
            CAPTURE + timedelta(minutes=1),
        )
        self.assert_temporal_rejection(membership=membership)

    def test_07_future_permission_grant(self):
        permission = PermissionGrant(
            40, 1, "DEVICE_READ", 99,
            CAPTURE + timedelta(hours=1),
        )
        device = DeviceGrant(
            50, 40, 1, "TEST-001", 99,
            CAPTURE + timedelta(hours=2),
        )
        field = FieldGrant(
            60, 50, 1, "TEST-001", "GAS_LEVEL_READ", 99,
            CAPTURE + timedelta(hours=3),
        )
        self.assert_temporal_rejection(
            permission=permission, device=device, field=field
        )

    def test_08_future_permission_revocation(self):
        permission = PermissionGrant(
            40, 1, "DEVICE_READ", 99,
            CAPTURE - timedelta(hours=3),
            CAPTURE + timedelta(minutes=1),
        )
        self.assert_temporal_rejection(permission=permission)

    def test_09_future_device_grant(self):
        device = DeviceGrant(
            50, 40, 1, "TEST-001", 99,
            CAPTURE + timedelta(hours=1),
        )
        field = FieldGrant(
            60, 50, 1, "TEST-001", "GAS_LEVEL_READ", 99,
            CAPTURE + timedelta(hours=2),
        )
        self.assert_temporal_rejection(device=device, field=field)

    def test_10_future_device_revocation(self):
        device = DeviceGrant(
            50, 40, 1, "TEST-001", 99,
            CAPTURE - timedelta(hours=2),
            CAPTURE + timedelta(minutes=1),
        )
        self.assert_temporal_rejection(device=device)

    def test_11_future_field_grant(self):
        field = FieldGrant(
            60, 50, 1, "TEST-001", "GAS_LEVEL_READ", 99,
            CAPTURE + timedelta(minutes=1),
        )
        self.assert_temporal_rejection(field=field)

    def test_12_future_field_revocation(self):
        field = FieldGrant(
            60, 50, 1, "TEST-001", "GAS_LEVEL_READ", 99,
            CAPTURE - timedelta(hours=1),
            CAPTURE + timedelta(minutes=1),
        )
        self.assert_temporal_rejection(field=field)

    def test_13_dubai_timezone(self):
        zone = ZoneInfo("Asia/Dubai")
        snapshot = make_fixture(
            session=SessionContext(
                "dubai-session", 1,
                CAPTURE.astimezone(zone) - timedelta(hours=3),
                CAPTURE.astimezone(zone) + timedelta(hours=1),
                CAPTURE.astimezone(zone) - timedelta(hours=1),
                1,
            )
        )
        self.assertEqual(snapshot.authorization_revision, 1)

    def test_14_india_timezone(self):
        zone = ZoneInfo("Asia/Kolkata")
        snapshot = make_fixture(
            session=SessionContext(
                "india-session", 1,
                CAPTURE.astimezone(zone) - timedelta(hours=3),
                CAPTURE.astimezone(zone) + timedelta(hours=1),
                CAPTURE.astimezone(zone) - timedelta(hours=1),
                1,
            )
        )
        self.assertEqual(snapshot.authorization_revision, 1)

    def test_15_future_session_expiry_is_permitted(self):
        snapshot = make_fixture()
        self.assertGreater(
            snapshot.principal.session.expires_at,
            snapshot.captured_at,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
