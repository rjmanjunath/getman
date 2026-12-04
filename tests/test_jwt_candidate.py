import time

import jwt
import pytest

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from backend.auth.jwt_candidate import (
    issue_access_token,
    verify_access_token,
)


ISSUER = "getman"
AUDIENCE = "getman-api"

KEY = Ed25519PrivateKey.generate()
PUBLIC = KEY.public_key()
OTHER_KEY = Ed25519PrivateKey.generate()

KEYS = {"getman-test-v1": PUBLIC}


def issue(**overrides):
    values = dict(
        private_key=KEY,
        key_id="getman-test-v1",
        issuer=ISSUER,
        audience=AUDIENCE,
        subject="synthetic-user",
        session_id="synthetic-session",
        authorization_revision=1,
    )
    values.update(overrides)
    return issue_access_token(**values)


def verify(token, **overrides):
    values = dict(
        public_keys=KEYS,
        issuer=ISSUER,
        audience=AUDIENCE,
    )
    values.update(overrides)
    return verify_access_token(token, **values)


def test_valid_token():
    assert verify(issue()) is not None


def test_wrong_audience():
    assert verify(issue(), audience="wrong-api") is None


def test_wrong_signing_key():
    assert verify(
        issue(),
        public_keys={"getman-test-v1": OTHER_KEY.public_key()},
    ) is None


def test_modified_signature():
    token = issue()
    header, payload, signature = token.split(".")
    replacement = "A" if signature[0] != "A" else "B"
    assert verify(f"{header}.{payload}.{replacement}{signature[1:]}") is None


def test_algorithm_substitution():
    token = jwt.encode(
        {"sub": "synthetic-user"},
        "synthetic-secret",
        algorithm="HS256",
        headers={"kid": "getman-test-v1", "typ": "JWT"},
    )
    assert verify(token) is None


def test_missing_claims():
    now = int(time.time())
    token = jwt.encode(
        {"sub": "synthetic-user", "iat": now, "exp": now + 300},
        KEY,
        algorithm="EdDSA",
        headers={"kid": "getman-test-v1", "typ": "JWT"},
    )
    assert verify(token) is None


def test_expired_token():
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "synthetic-user",
        "sid": "synthetic-session",
        "jti": "expired-test",
        "iat": now - 600,
        "nbf": now - 600,
        "exp": now - 300,
        "authz_rev": 1,
    }
    token = jwt.encode(
        claims, KEY, algorithm="EdDSA",
        headers={"kid": "getman-test-v1"},
    )
    assert verify(token) is None


def test_future_not_before():
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "synthetic-user",
        "sid": "synthetic-session",
        "jti": "future-test",
        "iat": now,
        "nbf": now + 300,
        "exp": now + 600,
        "authz_rev": 1,
    }
    token = jwt.encode(
        claims, KEY, algorithm="EdDSA",
        headers={"kid": "getman-test-v1"},
    )
    assert verify(token) is None


def test_unknown_key_id():
    token = issue()
    assert verify(
        token,
        public_keys={"different-key": PUBLIC},
    ) is None


def test_invalid_revision():
    with pytest.raises(ValueError):
        issue(authorization_revision=0)


def test_boolean_revision_rejected():
    with pytest.raises(ValueError):
        issue(authorization_revision=True)


def test_excessive_lifetime_rejected():
    with pytest.raises(ValueError):
        issue(lifetime_seconds=901)


def test_invalid_token_rejected():
    assert verify("not-a-jwt") is None


def test_key_rotation():
    old_key = KEY
    new_key = Ed25519PrivateKey.generate()

    old_token = issue()
    new_token = issue(
        private_key=new_key,
        key_id="getman-test-v2",
    )

    both_keys = {
        "getman-test-v1": old_key.public_key(),
        "getman-test-v2": new_key.public_key(),
    }

    assert verify(old_token, public_keys=both_keys) is not None
    assert verify(new_token, public_keys=both_keys) is not None

    # After retirement, the old signing key is no longer trusted.
    assert verify(
        old_token,
        public_keys={"getman-test-v2": new_key.public_key()},
    ) is None


