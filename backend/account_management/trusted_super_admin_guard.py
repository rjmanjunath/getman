from dataclasses import dataclass
from datetime import datetime, timezone


class TrustedAuthorizationDenied(PermissionError):
    pass


@dataclass(frozen=True)
class VerifiedSession:
    user_id: int
    role: str
    session_id: str
    authorization_revision: int


@dataclass(frozen=True)
class LockedAuthorizationState:
    user_id: int
    roles: tuple
    account_status: str
    deleted_at: datetime | None
    authorization_revision: int
    session_user_id: int
    session_id: str
    session_revision: int
    issued_at: datetime
    last_activity_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    identity_source: str


def valid_positive_integer(value):
    return (
        type(value) is int
        and 0 < value <= 18446744073709551615
    )


def utc(value):
    if not isinstance(value, datetime):
        raise TrustedAuthorizationDenied(
            "Invalid session timestamp"
        )

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def require_trusted_super_admin(
    principal,
    state,
    source_authorized,
    now,
):
    if not isinstance(principal, VerifiedSession):
        raise TrustedAuthorizationDenied(
            "Verified principal required"
        )

    if not isinstance(state, LockedAuthorizationState):
        raise TrustedAuthorizationDenied(
            "Locked authorization state required"
        )

    checks = (
        valid_positive_integer(principal.user_id),
        valid_positive_integer(state.user_id),
        valid_positive_integer(state.session_user_id),
        principal.user_id == state.user_id,
        principal.user_id == state.session_user_id,
        principal.role == "SUPER_ADMIN",
        state.roles == ("SUPER_ADMIN",),
        state.account_status == "ACTIVE",
        state.deleted_at is None,
        isinstance(principal.session_id, str),
        bool(principal.session_id),
        principal.session_id == state.session_id,
        valid_positive_integer(
            principal.authorization_revision
        ),
        valid_positive_integer(
            state.authorization_revision
        ),
        valid_positive_integer(state.session_revision),
        principal.authorization_revision
            == state.authorization_revision,
        principal.authorization_revision
            == state.session_revision,
        state.revoked_at is None,
        state.identity_source in ("LOCAL", "DATA_LOGGER"),
        source_authorized is True,
    )

    if not all(checks):
        raise TrustedAuthorizationDenied(
            "Super Admin authorization denied"
        )

    now = utc(now)

    if not (
        utc(state.issued_at)
        <= utc(state.last_activity_at)
        <= now
        < utc(state.expires_at)
    ):
        raise TrustedAuthorizationDenied(
            "Session expired or invalid"
        )

    return principal.user_id
