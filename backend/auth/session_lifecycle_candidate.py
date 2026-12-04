"""GETMAN offline server-side session lifecycle models."""

from dataclasses import dataclass
from datetime import datetime, timezone


def _require_text(value, name, maximum=128):
    if (
        type(value) is not str
        or not value.strip()
        or len(value) > maximum
    ):
        raise ValueError(f"Invalid {name}")


def _require_id(value, name):
    if type(value) is not int or value < 1:
        raise ValueError(f"Invalid {name}")


def _require_time(value, name):
    if (
        type(value) is not datetime
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError(f"Invalid {name}: timezone required")


def _utc(value):
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class SessionRecord:
    session_id: str
    user_id: int
    issued_at: datetime
    expires_at: datetime
    last_activity_at: datetime
    authorization_revision: int
    revoked_at: datetime | None = None

    def __post_init__(self):
        _require_text(self.session_id, "session_id")
        _require_id(self.user_id, "user_id")
        _require_id(
            self.authorization_revision,
            "authorization_revision",
        )

        for name in ("issued_at", "expires_at", "last_activity_at"):
            _require_time(getattr(self, name), name)

        issued = _utc(self.issued_at)
        expires = _utc(self.expires_at)
        activity = _utc(self.last_activity_at)

        if not issued <= activity < expires:
            raise ValueError("Invalid session chronology")

        if self.revoked_at is not None:
            _require_time(self.revoked_at, "revoked_at")
            if _utc(self.revoked_at) < issued:
                raise ValueError("Invalid revocation chronology")


@dataclass(frozen=True, slots=True)
class RefreshTokenRecord:
    token_id: str
    session_id: str
    token_hash: str
    issued_at: datetime
    expires_at: datetime
    consumed_at: datetime | None = None
    revoked_at: datetime | None = None
    replaced_by_token_id: str | None = None

    def __post_init__(self):
        _require_text(self.token_id, "token_id")
        _require_text(self.session_id, "session_id")

        if (
            type(self.token_hash) is not str
            or len(self.token_hash) != 64
            or any(c not in "0123456789abcdef"
                   for c in self.token_hash)
        ):
            raise ValueError("Invalid refresh token hash")

        _require_time(self.issued_at, "issued_at")
        _require_time(self.expires_at, "expires_at")

        if _utc(self.expires_at) <= _utc(self.issued_at):
            raise ValueError("Invalid refresh token expiry")

        for name in ("consumed_at", "revoked_at"):
            value = getattr(self, name)
            if value is not None:
                _require_time(value, name)
                if _utc(value) < _utc(self.issued_at):
                    raise ValueError(f"Invalid {name}")

        if self.replaced_by_token_id is not None:
            _require_text(
                self.replaced_by_token_id,
                "replaced_by_token_id",
            )
            if self.consumed_at is None:
                raise ValueError("Replacement requires consumption")


def session_is_active(session, now, current_revision):
    """Fail-closed session eligibility check."""

    if type(session) is not SessionRecord:
        return False

    try:
        session.__post_init__()
        _require_time(now, "now")
        _require_id(current_revision, "current_revision")

        return (
            session.revoked_at is None
            and session.authorization_revision == current_revision
            and _utc(session.issued_at) <= _utc(now)
            and _utc(session.last_activity_at) <= _utc(now)
            and _utc(now) < _utc(session.expires_at)
        )
    except (ValueError, TypeError, AttributeError):
        return False


def refresh_token_is_usable(
    token,
    session,
    now,
    current_revision,
):
    """Check refresh token and parent session eligibility."""

    if type(token) is not RefreshTokenRecord:
        return False

    if type(session) is not SessionRecord:
        return False

    try:
        token.__post_init__()

        if token.session_id != session.session_id:
            return False

        if token.consumed_at is not None:
            return False

        if token.revoked_at is not None:
            return False

        if not session_is_active(
            session, now, current_revision
        ):
            return False

        return (
            _utc(token.issued_at) <= _utc(now)
            and _utc(now) < _utc(token.expires_at)
            and _utc(token.expires_at) <= _utc(session.expires_at)
        )

    except (ValueError, TypeError, AttributeError):
        return False
