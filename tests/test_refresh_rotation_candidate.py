import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from backend.auth.session_lifecycle_candidate import SessionRecord
from backend.auth.refresh_rotation_candidate import (
    create_refresh_token,
    rotate_refresh_token,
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


class RefreshRotationTests(unittest.TestCase):

    def setUp(self):
        self.session = make_session()
        self.record, self.raw = create_refresh_token(
            self.session, NOW, 1
        )

    def rotate(self, **changes):
        values = dict(
            raw_token=self.raw,
            token_record=self.record,
            session=self.session,
            now=NOW + timedelta(minutes=1),
            current_revision=1,
        )
        values.update(changes)
        return rotate_refresh_token(**values)

    def test_01_initial_token_is_opaque(self):
        self.assertTrue(self.raw.startswith("getman_rt1."))
        self.assertNotIn(self.raw, self.record.token_hash)

    def test_02_token_hash_is_sha256(self):
        self.assertEqual(len(self.record.token_hash), 64)

    def test_03_successful_rotation(self):
        result = self.rotate()
        self.assertEqual(result.status, "ROTATED")
        self.assertIsNotNone(result.raw_token)
        self.assertIsNotNone(result.replacement_token)

    def test_04_old_token_consumed(self):
        result = self.rotate()
        self.assertIsNotNone(result.previous_token.consumed_at)

    def test_05_replacement_links_old_token(self):
        result = self.rotate()
        self.assertEqual(
            result.previous_token.replaced_by_token_id,
            result.replacement_token.token_id,
        )

    def test_06_new_token_has_new_secret(self):
        result = self.rotate()
        self.assertNotEqual(self.raw, result.raw_token)

    def test_07_wrong_secret_rejected(self):
        altered = self.raw[:-1] + (
            "A" if self.raw[-1] != "A" else "B"
        )
        self.assertEqual(
            self.rotate(raw_token=altered).status,
            "REJECTED",
        )

    def test_08_wrong_session_rejected(self):
        other = make_session(session_id="other-device")
        self.assertEqual(
            self.rotate(session=other).status,
            "REJECTED",
        )

    def test_09_stale_revision_rejected(self):
        self.assertEqual(
            self.rotate(current_revision=2).status,
            "REJECTED",
        )

    def test_10_consumed_token_replay_detected(self):
        consumed = replace(
            self.record,
            consumed_at=NOW,
            replaced_by_token_id="replacement-001",
        )
        result = self.rotate(token_record=consumed)
        self.assertEqual(result.status, "REPLAY_DETECTED")
        self.assertIsNotNone(result.session.revoked_at)

    def test_11_expired_session_rejected(self):
        expired = make_session(
            expires_at=NOW - timedelta(seconds=1),
            last_activity_at=NOW - timedelta(minutes=5),
        )
        result = self.rotate(session=expired)
        self.assertEqual(result.status, "REJECTED")

    def test_12_expired_refresh_token_rejected(self):
        expired = replace(
            self.record,
            issued_at=NOW - timedelta(minutes=2),
            expires_at=NOW - timedelta(seconds=1),
        )
        result = self.rotate(token_record=expired)
        self.assertEqual(result.status, "REJECTED")

    def test_13_revoked_session_rejected(self):
        revoked = make_session(revoked_at=NOW)
        result = self.rotate(session=revoked)
        self.assertEqual(result.status, "REJECTED")

    def test_14_replacement_expiry_within_session(self):
        result = self.rotate()
        self.assertLessEqual(
            result.replacement_token.expires_at,
            result.session.expires_at,
        )

    def test_15_invalid_token_format_rejected(self):
        self.assertEqual(
            self.rotate(raw_token="invalid").status,
            "REJECTED",
        )

    def test_16_wrong_token_id_rejected(self):
        altered = "getman_rt1.other-id.secret"
        self.assertEqual(
            self.rotate(raw_token=altered).status,
            "REJECTED",
        )

    def test_17_invalid_lifetime_rejected(self):
        with self.assertRaises(ValueError):
            self.rotate(lifetime_seconds=0)

    def test_18_naive_time_rejected(self):
        with self.assertRaises(ValueError):
            self.rotate(now=datetime(2026, 11, 24, 12))

    def test_19_multiple_devices_independent(self):
        other = make_session(session_id="session-device-002")
        other_record, other_raw = create_refresh_token(
            other, NOW, 1
        )
        result = rotate_refresh_token(
            other_raw,
            other_record,
            other,
            NOW + timedelta(minutes=1),
            1,
        )
        self.assertEqual(result.status, "ROTATED")
        self.assertIsNone(self.session.revoked_at)




import hashlib
import pytest


@pytest.mark.parametrize("consumed", [False, True])
@pytest.mark.parametrize("token_id,secret", [
    ("valid-id", ""),
    ("valid-id", "bad secret"),
    ("valid-id", "bad+secret"),
    ("valid-id", "bad/secret"),
    ("valid-id", "bad=secret"),
    ("valid-id", "secret" + chr(233)),
    ("valid-id", "secret" + chr(10)),
    (chr(233), "valid-secret"),
    ("bad id", "valid-secret"),
    ("bad+id", "valid-secret"),
    ("bad/id", "valid-secret"),
    ("bad=id", "valid-secret"),
    ("bad" + chr(10) + "id", "valid-secret"),
    ("valid-id", "secret\\u00e9"),
    ("valid-id", "secret\\n"),
    ("\\u00e9", "valid-secret"),
])
def test_standalone_rejects_malformed_token(token_id, secret, consumed):
    session = make_session()
    record, unused = create_refresh_token(session, NOW, 1)
    record = replace(
        record,
        token_id=token_id,
        token_hash=hashlib.sha256(secret.encode()).hexdigest(),
        consumed_at=NOW if consumed else None,
    )
    result = rotate_refresh_token(
        f"getman_rt1.{token_id}.{secret}",
        record, session, NOW + timedelta(minutes=1), 1,
    )
    assert result.status == "REJECTED"
    assert result.session == session
    assert result.previous_token is None
    assert result.replacement_token is None
    assert result.raw_token is None




@pytest.mark.parametrize("consumed", [False, True])
@pytest.mark.parametrize("kind", ["empty-id", "long-id", "long-raw", "extra-part"])
def test_standalone_rejects_token_boundary(kind, consumed):
    session = make_session()
    record, raw = create_refresh_token(session, NOW, 1)
    prefix, token_id, secret = raw.split(".")
    if kind == "empty-id":
        raw = f"{prefix}..{secret}"
    elif kind == "long-id":
        raw = f"{prefix}.{'A' * 129}.{secret}"
    elif kind == "long-raw":
        raw = f"{prefix}.{token_id}.{'A' * 512}"
    else:
        raw += ".extra"
    record = replace(record, consumed_at=NOW if consumed else None)
    result = rotate_refresh_token(
        raw, record, session, NOW + timedelta(minutes=1), 1)
    assert result.status == "REJECTED"
    assert result.session == session
    assert result.previous_token is None
    assert result.replacement_token is None
    assert result.raw_token is None




@pytest.mark.parametrize("consumed", [False, True])
def test_malformed_stored_identifier_rejected(consumed):
    session = make_session()
    record, raw = create_refresh_token(session, NOW, 1)
    record = replace(
        record,
        token_id="stored-" + chr(233),
        consumed_at=NOW if consumed else None,
    )
    result = rotate_refresh_token(
        raw, record, session, NOW + timedelta(minutes=1), 1)
    assert result.status == "REJECTED"
    assert result.session == session
    assert result.previous_token is None
    assert result.replacement_token is None
    assert result.raw_token is None


if __name__ == "__main__":
    unittest.main()
