"""GETMAN offline trusted authentication principal candidate."""
from dataclasses import dataclass
from datetime import datetime, timezone

from backend.auth.jwt_candidate import verify_access_token
from backend.auth.session_lifecycle_candidate import (
    SessionRecord,
    session_is_active,
)
from services.authorization_models_candidate import (
    AccountStatus,
    AuthorizationPrincipal,
    Role,
    SessionContext,
    is_principal_eligible,
)

MAX_USER_ID = (1 << 64) - 1
MAX_AUTHORIZATION_REVISION = (1 << 64) - 1


@dataclass(frozen=True, slots=True)
class TrustedIdentityRecord:
    """Identity data supplied by a trusted server-side repository."""

    user_id: int
    account_status: AccountStatus
    roles: tuple[Role, ...]
    session: SessionRecord
    current_revision: int


def _parse_subject(value):
    if type(value) is not str or not 1 <= len(value) <= 20:
        return None
    if value[0] == "0" or any(c not in "0123456789" for c in value):
        return None
    user_id = int(value)
    return user_id if 1 <= user_id <= MAX_USER_ID else None


def _valid_identifier(value, maximum):
    return (
        type(value) is str and 1 <= len(value) <= maximum
        and value.isascii() and value.isprintable()
        and value == value.strip()
    )


def _valid_revision(value):
    return type(value) is int and 1 <= value <= MAX_AUTHORIZATION_REVISION


def _identity_is_eligible(record, user_id, session_id, revision, now):
    if type(record) is not TrustedIdentityRecord:
        return False
    if type(user_id) is not int or not 1 <= user_id <= MAX_USER_ID:
        return False
    if type(record.user_id) is not int or record.user_id != user_id:
        return False
    if record.account_status is not AccountStatus.ACTIVE:
        return False
    if type(record.roles) is not tuple or len(record.roles) != 1:
        return False
    if type(record.roles[0]) is not Role:
        return False
    if not _valid_revision(revision) or not _valid_revision(record.current_revision):
        return False
    if revision != record.current_revision:
        return False
    session = record.session
    if type(session) is not SessionRecord:
        return False
    if not _valid_identifier(session_id, 128):
        return False
    if session.session_id != session_id or session.user_id != user_id:
        return False
    return session_is_active(session, now, record.current_revision)


def _build_principal(record, user_id, session_id, revision, now):
    if not _identity_is_eligible(
        record, user_id, session_id, revision, now
    ):
        return None
    session = record.session
    try:
        context = SessionContext(
            session_id=session.session_id,
            user_id=session.user_id,
            issued_at=session.issued_at,
            expires_at=session.expires_at,
            last_activity_at=session.last_activity_at,
            authorization_revision=session.authorization_revision,
            revoked_at=session.revoked_at,
        )
        principal = AuthorizationPrincipal(
            user_id=record.user_id,
            subject=str(record.user_id),
            role=record.roles[0],
            account_status=record.account_status,
            session=context,
        )
    except (ValueError, TypeError, AttributeError):
        return None
    if not is_principal_eligible(principal, now, revision):
        return None
    return principal


def _validated_claims(claims, now):
    if type(claims) is not dict:
        return None
    user_id = _parse_subject(claims.get("sub"))
    sid = claims.get("sid")
    revision = claims.get("authz_rev")
    if user_id is None or not _valid_identifier(sid, 128):
        return None
    if not _valid_revision(revision):
        return None
    if not _valid_identifier(claims.get("jti"), 256):
        return None
    iat, nbf, exp = (claims.get(k) for k in ("iat", "nbf", "exp"))
    if any(type(v) is not int for v in (iat, nbf, exp)):
        return None
    if type(now) is not datetime or now.utcoffset() is None:
        return None
    current = now.timestamp()
    if not 0 <= iat <= nbf <= current < exp:
        return None
    if not 1 <= exp - iat <= 900:
        return None
    return user_id, sid, revision


def authenticate_access_token(
    token, *, public_keys, issuer, audience, identity_lookup
):
    """Return a trusted principal or None; infrastructure errors propagate."""
    if not callable(identity_lookup):
        raise TypeError("Trusted identity lookup required")
    if not _valid_identifier(issuer, 256) or not _valid_identifier(audience, 256):
        raise ValueError("Invalid authentication configuration")
    claims = verify_access_token(
        token, public_keys=public_keys, issuer=issuer, audience=audience
    )
    identity = _validated_claims(claims, datetime.now(timezone.utc))
    if identity is None:
        return None
    user_id, session_id, revision = identity
    record = identity_lookup(user_id=user_id, session_id=session_id)
    now = datetime.now(timezone.utc)
    if _validated_claims(claims, now) != identity:
        return None
    return _build_principal(record, user_id, session_id, revision, now)
