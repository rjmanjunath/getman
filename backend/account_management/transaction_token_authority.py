from dataclasses import dataclass
from datetime import datetime, timezone

from .trusted_super_admin_guard import (
    VerifiedSession,
    TrustedAuthorizationDenied,
    valid_positive_integer,
)


@dataclass(frozen=True)
class TransactionAuthority:
    principal: VerifiedSession
    token_expires_at: int


def bind_verified_transaction_claims(claims):
    """
    Accept only the internal output of the existing
    verified transaction_principal dependency.

    Never accept HTTP request body data here.
    """

    if type(claims) is not dict:
        raise TrustedAuthorizationDenied(
            "Invalid transaction authority"
        )

    uid = claims.get("user_id")
    revision = claims.get("revision")
    sid = claims.get("session_id")
    role = claims.get("role")
    expiry = claims.get("expires_at")

    if not (
        valid_positive_integer(uid)
        and valid_positive_integer(revision)
        and type(sid) is str
        and 1 <= len(sid) <= 128
        and role == "SUPER_ADMIN"
        and type(expiry) is int
        and expiry > 0
    ):
        raise TrustedAuthorizationDenied(
            "Invalid transaction authority"
        )

    authority = TransactionAuthority(
        principal=VerifiedSession(
            uid,role,sid,revision
        ),
        token_expires_at=expiry,
    )

    require_unexpired_token(authority)

    return authority


def require_unexpired_token(authority):
    if type(authority) is not TransactionAuthority:
        raise TrustedAuthorizationDenied(
            "Verified transaction authority required"
        )

    if (
        type(authority.token_expires_at) is not int
        or datetime.now(timezone.utc).timestamp()
           >= authority.token_expires_at
    ):
        raise TrustedAuthorizationDenied(
            "Access token expired"
        )

    return authority.principal
