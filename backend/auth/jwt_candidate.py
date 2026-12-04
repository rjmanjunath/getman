"""GETMAN isolated Ed25519 JWT access-token candidate."""

from collections.abc import Mapping
from datetime import datetime, timezone
import secrets

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


MAX_ACCESS_TOKEN_SECONDS = 900
MAX_TOKEN_LENGTH = 8192

REQUIRED_CLAIMS = (
    "iss", "aud", "sub", "sid", "jti",
    "iat", "nbf", "exp", "authz_rev",
)


def _require_text(value, name, maximum=256):
    if (
        type(value) is not str
        or not value.strip()
        or len(value) > maximum
    ):
        raise ValueError(f"Invalid {name}")


def _require_revision(value):
    if type(value) is not int or value < 1:
        raise ValueError("Invalid authorization revision")


def issue_access_token(
    *,
    private_key,
    key_id,
    issuer,
    audience,
    subject,
    session_id,
    authorization_revision,
    lifetime_seconds=900,
):
    """Issue a short-lived EdDSA access token."""

    if not isinstance(private_key, Ed25519PrivateKey):
        raise ValueError("Invalid signing key")

    _require_text(key_id, "key_id", 64)
    _require_text(issuer, "issuer")
    _require_text(audience, "audience")
    _require_text(subject, "subject")
    _require_text(session_id, "session_id")

    _require_revision(authorization_revision)

    if (
        type(lifetime_seconds) is not int
        or not 1 <= lifetime_seconds <= MAX_ACCESS_TOKEN_SECONDS
    ):
        raise ValueError("Invalid token lifetime")

    now = int(datetime.now(timezone.utc).timestamp())

    claims = {
        "iss": issuer,
        "aud": audience,
        "sub": subject,
        "sid": session_id,
        "jti": secrets.token_urlsafe(24),
        "iat": now,
        "nbf": now,
        "exp": now + lifetime_seconds,
        "authz_rev": authorization_revision,
    }

    return jwt.encode(
        claims,
        private_key,
        algorithm="EdDSA",
        headers={
            "kid": key_id,
            "typ": "JWT",
        },
    )


def verify_access_token(
    token,
    *,
    public_keys,
    issuer,
    audience,
):
    """
    Verify an access token.

    Returns validated claims or None for invalid tokens.
    Cryptographic infrastructure failures are not suppressed.
    """

    if type(token) is not str or not token or len(token) > MAX_TOKEN_LENGTH:
        return None

    if not isinstance(public_keys, Mapping):
        return None

    try:
        header = jwt.get_unverified_header(token)

        if header.get("alg") != "EdDSA":
            return None

        if header.get("typ") != "JWT":
            return None

        key_id = header.get("kid")

        if type(key_id) is not str or not key_id:
            return None

        public_key = public_keys.get(key_id)

        if not isinstance(public_key, Ed25519PublicKey):
            return None

        claims = jwt.decode(
            token,
            public_key,
            algorithms=["EdDSA"],
            issuer=issuer,
            audience=audience,
            options={
                "require": list(REQUIRED_CLAIMS),
                "verify_signature": True,
                "verify_exp": True,
                "verify_iat": True,
                "verify_nbf": True,
                "strict_aud": True,
            },
        )

        for name in ("sub", "sid", "jti", "iss", "aud"):
            if type(claims.get(name)) is not str:
                return None

        for name in ("iat", "nbf", "exp", "authz_rev"):
            if type(claims.get(name)) is not int:
                return None

        if claims["authz_rev"] < 1:
            return None

        if claims["exp"] <= claims["iat"]:
            return None

        if claims["exp"] - claims["iat"] > MAX_ACCESS_TOKEN_SECONDS:
            return None

        return claims

    except jwt.InvalidTokenError:
        return None
