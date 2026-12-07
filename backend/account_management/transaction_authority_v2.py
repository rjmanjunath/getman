"""Bind trusted transaction claims to account authority."""

from .trusted_super_admin_guard import (
    VerifiedSession,
    TrustedAuthorizationDenied,
    valid_positive_integer,
)

from .trusted_account_guard_v2 import (
    ACCOUNT_ACTOR_ROLES,
)

from .transaction_token_authority import (
    TransactionAuthority,
    require_unexpired_token,
)


def bind_account_transaction_claims(claims):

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
        and type(role) is str
        and role in ACCOUNT_ACTOR_ROLES
        and type(expiry) is int
        and expiry > 0
    ):
        raise TrustedAuthorizationDenied(
            "Invalid transaction authority"
        )

    authority = TransactionAuthority(
        principal=VerifiedSession(
            uid,
            role,
            sid,
            revision,
        ),
        token_expires_at=expiry,
    )

    require_unexpired_token(authority)

    return authority
