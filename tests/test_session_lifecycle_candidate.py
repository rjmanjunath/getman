import unittest
from datetime import datetime, timedelta, timezone

from backend.auth.session_lifecycle_candidate import (
    SessionRecord,
    RefreshTokenRecord,
    session_is_active,
    refresh_token_is_usable,
)

NOW = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)


def make_session(**changes):
    values = dict(
        session_id="session-device-001",
        user_id=100,
        issued_at=NOW - timedelta(hours=1),
        expires_at=NOW + timedelta(days=7),
        last_activity_at=NOW - timedelta(minutes=5),
        authorization_revision=1,
    )
    values.update(changes)
    return SessionRecord(**values)


def make_token(session=None, **changes):
    session = session or make_session()
    values = dict(
        token_id="refresh-001",
        session_id=session.session_id,
        token_hash="a" * 64,
        issued_at=NOW - timedelta(minutes=30),
        expires_at=NOW + timedelta(days=1),
    )
    values.update(changes)
    return RefreshTokenRecord(**values)


class SessionLifecycleTests(unittest.TestCase):

    def test_01_active_session(self):
        self.assertTrue(
            session_is_active(make_session(), NOW, 1)
        )

    def test_02_revoked_session(self):
        session = make_session(revoked_at=NOW)
        self.assertFalse(session_is_active(session, NOW, 1))

    def test_03_expired_session(self):
        session = make_session(
            expires_at=NOW - timedelta(seconds=1)
        )
        self.assertFalse(session_is_active(session, NOW, 1))

    def test_04_stale_authorization_revision(self):
        self.assertFalse(
            session_is_active(make_session(), NOW, 2)
        )

    def test_05_future_session_rejected(self):
        session = make_session(
            issued_at=NOW + timedelta(minutes=1),
            last_activity_at=NOW + timedelta(minutes=1),
        )
        self.assertFalse(session_is_active(session, NOW, 1))

    def test_06_naive_datetime_rejected(self):
        with self.assertRaises(ValueError):
            make_session(issued_at=datetime(2026, 11, 24))

    def test_07_multiple_sessions_supported(self):
        first = make_session(session_id="device-001")
        second = make_session(session_id="device-002")
        self.assertTrue(session_is_active(first, NOW, 1))
        self.assertTrue(session_is_active(second, NOW, 1))

    def test_08_valid_refresh_token(self):
        session = make_session()
        self.assertTrue(
            refresh_token_is_usable(
                make_token(session), session, NOW, 1
            )
        )

    def test_09_consumed_refresh_token_rejected(self):
        session = make_session()
        token = make_token(
            session, consumed_at=NOW
        )
        self.assertFalse(
            refresh_token_is_usable(token, session, NOW, 1)
        )

    def test_10_revoked_refresh_token_rejected(self):
        session = make_session()
        token = make_token(
            session, revoked_at=NOW
        )
        self.assertFalse(
            refresh_token_is_usable(token, session, NOW, 1)
        )

    def test_11_wrong_session_rejected(self):
        session = make_session()
        other = make_session(session_id="device-002")
        self.assertFalse(
            refresh_token_is_usable(
                make_token(session), other, NOW, 1
            )
        )

    def test_12_token_expiring_after_session_rejected(self):
        session = make_session()
        token = make_token(
            session,
            expires_at=session.expires_at + timedelta(days=1),
        )
        self.assertFalse(
            refresh_token_is_usable(token, session, NOW, 1)
        )

    def test_13_invalid_token_hash_rejected(self):
        with self.assertRaises(ValueError):
            make_token(token_hash="not-a-valid-hash")

    def test_14_replacement_requires_consumption(self):
        with self.assertRaises(ValueError):
            make_token(replaced_by_token_id="refresh-002")


if __name__ == "__main__":
    unittest.main()
