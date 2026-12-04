"""GETMAN offline refresh-token rotation and replay protection."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

from backend.auth.session_lifecycle_candidate import (
    SessionRecord,
    RefreshTokenRecord,
    session_is_active,
    refresh_token_is_usable,
)

TOKEN_PREFIX = "getman_rt1"
MAX_REFRESH_SECONDS = 30 * 24 * 60 * 60


@dataclass(frozen=True, slots=True)
class RotationResult:
    status: str
    session: SessionRecord
    previous_token: RefreshTokenRecord | None = None
    replacement_token: RefreshTokenRecord | None = None
    raw_token: str | None = None


def parse_refresh_token(raw_token):
    """Validate opaque token format without authenticating it."""
    if type(raw_token) is not str or len(raw_token) > 512:
        return None
    parts = raw_token.split(".")
    if len(parts) != 3 or parts[0] != TOKEN_PREFIX:
        return None
    _, token_id, secret = parts
    allowed = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
    if not token_id or len(token_id) > 128 or not secret:
        return None
    if any(c not in allowed for c in token_id + secret):
        return None
    return token_id, secret


def _require_time(now):
    if (
        type(now) is not datetime
        or now.tzinfo is None
        or now.utcoffset() is None
    ):
        raise ValueError("Timezone-aware datetime required")


def _make_token(session, now, lifetime_seconds):
    token_id = secrets.token_urlsafe(18)
    secret = secrets.token_urlsafe(32)

    raw = f"{TOKEN_PREFIX}.{token_id}.{secret}"

    expires = min(
        now + timedelta(seconds=lifetime_seconds),
        session.expires_at,
    )

    record = RefreshTokenRecord(
        token_id=token_id,
        session_id=session.session_id,
        token_hash=hashlib.sha256(secret.encode()).hexdigest(),
        issued_at=now,
        expires_at=expires,
    )

    return record, raw


def create_refresh_token(
    session,
    now,
    current_revision,
    lifetime_seconds=MAX_REFRESH_SECONDS,
):
    """Create an initial opaque refresh token for an active session."""

    _require_time(now)

    if (
        type(lifetime_seconds) is not int
        or not 1 <= lifetime_seconds <= MAX_REFRESH_SECONDS
    ):
        raise ValueError("Invalid refresh lifetime")

    if not session_is_active(session, now, current_revision):
        raise ValueError("Session is not eligible")

    return _make_token(session, now, lifetime_seconds)


def rotate_refresh_token(
    raw_token,
    token_record,
    session,
    now,
    current_revision,
    lifetime_seconds=MAX_REFRESH_SECONDS,
):
    """
    Pure rotation decision.

    The caller must persist the returned changes atomically.
    Replay detection requests session-wide revocation.
    """

    _require_time(now)

    if (
        type(lifetime_seconds) is not int
        or not 1 <= lifetime_seconds <= MAX_REFRESH_SECONDS
    ):
        raise ValueError("Invalid refresh lifetime")

    if type(raw_token) is not str or len(raw_token) > 512:
        return RotationResult("REJECTED", session)

    if type(token_record) is not RefreshTokenRecord:
        return RotationResult("REJECTED", session)

    if type(session) is not SessionRecord:
        return RotationResult("REJECTED", session)

    parsed = parse_refresh_token(raw_token)
    if parsed is None:
        return RotationResult("REJECTED", session)
    token_id, secret = parsed

    if (
        type(token_record.token_id) is not str
        or not token_record.token_id.isascii()
    ):
        return RotationResult("REJECTED", session)

    if (
        not hmac.compare_digest(token_id, token_record.token_id)
        or token_record.session_id != session.session_id
    ):
        return RotationResult("REJECTED", session)

    supplied_hash = hashlib.sha256(secret.encode()).hexdigest()

    if not hmac.compare_digest(
        supplied_hash, token_record.token_hash
    ):
        return RotationResult("REJECTED", session)

    # A valid previously consumed token is evidence of replay.
    if token_record.consumed_at is not None:
        revoked_session = session

        if session.revoked_at is None:
            if now < session.issued_at:
                return RotationResult("REJECTED", session)

            revoked_session = replace(
                session,
                revoked_at=now,
            )

        return RotationResult(
            "REPLAY_DETECTED",
            revoked_session,
            previous_token=token_record,
        )

    if not refresh_token_is_usable(
        token_record, session, now, current_revision
    ):
        return RotationResult("REJECTED", session)

    replacement, replacement_raw = _make_token(
        session, now, lifetime_seconds
    )

    consumed = replace(
        token_record,
        consumed_at=now,
        replaced_by_token_id=replacement.token_id,
    )

    updated_session = replace(
        session,
        last_activity_at=now,
    )

    return RotationResult(
        "ROTATED",
        updated_session,
        previous_token=consumed,
        replacement_token=replacement,
        raw_token=replacement_raw,
    )
