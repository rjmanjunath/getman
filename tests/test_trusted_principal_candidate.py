"""Offline trusted principal security tests."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from backend.auth.jwt_candidate import issue_access_token
from backend.auth.session_lifecycle_candidate import SessionRecord
from backend.auth.trusted_principal_candidate import (
    TrustedIdentityRecord, authenticate_access_token,
)
from services.authorization_models_candidate import (
    AccountStatus, AuthorizationPrincipal, Role,
)

ISSUER = "getman-test"
AUDIENCE = "getman-test-api"
KEY_ID = "synthetic-key-001"
SESSION_ID = "synthetic-session-001"
USER_ID = 100
REVISION = 7


class FakeIdentityLookup:
    def __init__(self, record):
        self.record = record
        self.calls = []

    def __call__(self, *, user_id, session_id):
        self.calls.append((user_id, session_id))
        return self.record


@pytest.fixture
def auth_fixture():
    key = Ed25519PrivateKey.generate()
    now = datetime.now(timezone.utc)
    session = SessionRecord(
        session_id=SESSION_ID, user_id=USER_ID,
        issued_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(hours=1),
        last_activity_at=now - timedelta(seconds=10),
        authorization_revision=REVISION,
    )
    record = TrustedIdentityRecord(
        USER_ID, AccountStatus.ACTIVE, (Role.ADMIN,), session, REVISION
    )
    token = issue_access_token(
        private_key=key, key_id=KEY_ID, issuer=ISSUER,
        audience=AUDIENCE, subject=str(USER_ID),
        session_id=SESSION_ID, authorization_revision=REVISION,
    )
    return key, token, record


def authenticate(key, token, lookup):
    return authenticate_access_token(
        token, public_keys={KEY_ID: key.public_key()},
        issuer=ISSUER, audience=AUDIENCE, identity_lookup=lookup,
    )


@pytest.mark.parametrize("role", list(Role))
def test_authenticate_recognized_role(auth_fixture, role):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(replace(record, roles=(role,)))
    principal = authenticate(key, token, lookup)
    assert type(principal) is AuthorizationPrincipal
    assert principal.user_id == USER_ID
    assert principal.subject == str(USER_ID)
    assert principal.role is role
    assert principal.account_status is AccountStatus.ACTIVE
    assert principal.session.session_id == SESSION_ID
    assert principal.session.user_id == USER_ID
    assert principal.session.authorization_revision == REVISION
    assert lookup.calls == [(USER_ID, SESSION_ID)]


def modified_token(key, token, **changes):
    claims = jwt.decode(token, options={"verify_signature": False})
    claims.update(changes)
    return jwt.encode(
        claims, key, algorithm="EdDSA",
        headers={"kid": KEY_ID, "typ": "JWT"},
    )


@pytest.mark.parametrize("subject", [
    "", "0", "00", "0100", "-100", "+100",
    " 100", "100 ", "100.0", "1e2", "100\u0009",
    "\u0661\u0660\u0660", "\uff11\uff10\uff10",
    "18446744073709551616", "9" * 100,
    100, True, None,
])
def test_invalid_subject_denied(auth_fixture, subject):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(record)
    invalid = modified_token(key, token, sub=subject)
    assert authenticate(key, invalid, lookup) is None
    assert lookup.calls == []


@pytest.mark.parametrize("user_id", [1, 18446744073709551615])
def test_valid_subject_boundary(auth_fixture, user_id):
    key, token, record = auth_fixture
    session = replace(record.session, user_id=user_id)
    record = replace(record, user_id=user_id, session=session)
    lookup = FakeIdentityLookup(record)
    token = modified_token(key, token, sub=str(user_id))
    principal = authenticate(key, token, lookup)
    assert type(principal) is AuthorizationPrincipal
    assert principal.user_id == user_id
    assert principal.subject == str(user_id)
    assert principal.session.user_id == user_id
    assert lookup.calls == [(user_id, SESSION_ID)]


@pytest.mark.parametrize("attack", [
    "wrong_signature", "unknown_key", "hs256", "unsigned",
])
def test_cryptographic_rejection(auth_fixture, attack):
    key, token, record = auth_fixture
    claims = jwt.decode(token, options={"verify_signature": False})
    headers = {"kid": KEY_ID, "typ": "JWT"}
    if attack == "wrong_signature":
        invalid = jwt.encode(claims, Ed25519PrivateKey.generate(),
                             algorithm="EdDSA", headers=headers)
    elif attack == "unknown_key":
        headers["kid"] = "unknown-synthetic-key"
        invalid = jwt.encode(claims, key, algorithm="EdDSA", headers=headers)
    elif attack == "hs256":
        invalid = jwt.encode(claims, b"x" * 32,
                             algorithm="HS256", headers=headers)
    else:
        invalid = jwt.encode(claims, "", algorithm="none", headers=headers)
    lookup = FakeIdentityLookup(record)
    assert authenticate(key, invalid, lookup) is None
    assert lookup.calls == []


@pytest.mark.parametrize("changes", [
    {"iss": "wrong-issuer"}, {"iss": ""},
    {"aud": "wrong-audience"}, {"aud": ""},
    {"aud": [AUDIENCE]}, {"aud": [AUDIENCE, "other-api"]},
])
def test_issuer_audience_rejection(auth_fixture, changes):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(record)
    assert authenticate(key, modified_token(key, token, **changes), lookup) is None
    assert lookup.calls == []


@pytest.mark.parametrize("headers", [
    {"kid": KEY_ID, "typ": "OTHER"},
    {"kid": KEY_ID, "typ": ""},
    {"typ": "JWT"},
    {"kid": "", "typ": "JWT"},
])
def test_header_rejection(auth_fixture, headers):
    key, token, record = auth_fixture
    claims = jwt.decode(token, options={"verify_signature": False})
    invalid = jwt.encode(claims, key, algorithm="EdDSA", headers=headers)
    lookup = FakeIdentityLookup(record)
    assert authenticate(key, invalid, lookup) is None
    assert lookup.calls == []


@pytest.mark.parametrize("missing", [
    "iss", "aud", "sub", "sid", "jti",
    "iat", "nbf", "exp", "authz_rev",
])
def test_missing_required_claim(auth_fixture, missing):
    key, token, record = auth_fixture
    claims = jwt.decode(token, options={"verify_signature": False})
    del claims[missing]
    invalid = jwt.encode(
        claims, key, algorithm="EdDSA",
        headers={"kid": KEY_ID, "typ": "JWT"},
    )
    lookup = FakeIdentityLookup(record)
    assert authenticate(key, invalid, lookup) is None
    assert lookup.calls == []


@pytest.mark.parametrize("claim", ["iat", "nbf", "exp"])
@pytest.mark.parametrize("value", [
    None, True, False, [], {}, "", "invalid", "123", 1.5,
    float("inf"), float("-inf"), float("nan"),
])
def test_malformed_timestamp_claim(auth_fixture, claim, value):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(record)
    invalid = modified_token(key, token, **{claim: value})
    try:
        assert authenticate(key, invalid, lookup) is None
    finally:
        assert lookup.calls == []


@pytest.mark.parametrize("claim,maximum", [("sid", 128), ("jti", 256)])
@pytest.mark.parametrize("value", [
    None, True, False, 123, 1.5, [], {},
    "", " ", " leading", "trailing ",
    "a\t", "a\n", "a\x00", "a\x7f",
    "\u00e9", "\u0661", "oversized",
])
def test_malformed_identifier_claim(auth_fixture, claim, maximum, value):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(record)
    if value == "oversized":
        value = "x" * (maximum + 1)
    invalid = modified_token(key, token, **{claim: value})
    try:
        assert authenticate(key, invalid, lookup) is None
    finally:
        assert lookup.calls == []


@pytest.mark.parametrize("revision", [
    None, True, False, 0, -1, -100,
    "", "7", "invalid", 7.0, 7.5, [], {},
    18446744073709551616, 10 ** 100,
    float("inf"), float("-inf"), float("nan"),
])
def test_malformed_revision_claim(auth_fixture, revision):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(record)
    invalid = modified_token(key, token, authz_rev=revision)
    try:
        assert authenticate(key, invalid, lookup) is None
    finally:
        assert lookup.calls == []


@pytest.mark.parametrize("offsets", [
    (-120, -120, -60),
    (-120, -120, 0),
    (60, 60, 120),
    (-60, 60, 120),
    (-60, -120, 120),
    (-60, -60, -60),
    (-60, -60, -120),
    (-60, -60, 841),
])
def test_invalid_token_chronology(auth_fixture, offsets):
    key, token, record = auth_fixture
    now = int(datetime.now(timezone.utc).timestamp())
    iat, nbf, exp = (now + offset for offset in offsets)
    invalid = modified_token(key, token, iat=iat, nbf=nbf, exp=exp)
    lookup = FakeIdentityLookup(record)
    assert authenticate(key, invalid, lookup) is None
    assert lookup.calls == []


@pytest.mark.parametrize("lifetime", [1, 900])
def test_valid_token_lifetime(auth_fixture, lifetime, monkeypatch):
    import backend.auth.trusted_principal_candidate as provider
    key, token, record = auth_fixture
    now = datetime.now(timezone.utc)
    timestamp = int(now.timestamp())

    class FixedClock:
        @staticmethod
        def now(tz=None):
            return now

    original = provider._validated_claims

    def validate_at_fixed_time(claims, ignored_now):
        return original(claims, now)

    monkeypatch.setattr(jwt.api_jwt, "datetime", FixedClock)
    monkeypatch.setattr(provider, "_validated_claims", validate_at_fixed_time)
    token = modified_token(key, token, iat=timestamp,
                           nbf=timestamp, exp=timestamp + lifetime)
    lookup = FakeIdentityLookup(record)
    principal = authenticate(key, token, lookup)
    assert type(principal) is AuthorizationPrincipal
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("scenario", [
    "missing_record", "wrong_record_type",
    "wrong_account", "boolean_account",
    "string_account", "wrong_session_owner",
    "wrong_session_id", "missing_session",
    "wrong_session_type",
])
def test_identity_ownership_rejection(auth_fixture, scenario):
    key, token, record = auth_fixture
    records = {
        "missing_record": None,
        "wrong_record_type": {},
        "wrong_account": replace(record, user_id=USER_ID + 1),
        "boolean_account": replace(record, user_id=True),
        "string_account": replace(record, user_id=str(USER_ID)),
        "wrong_session_owner": replace(record, session=replace(
            record.session, user_id=USER_ID + 1)),
        "wrong_session_id": replace(record, session=replace(
            record.session, session_id="different-session")),
        "missing_session": replace(record, session=None),
        "wrong_session_type": replace(record, session={}),
    }
    lookup = FakeIdentityLookup(records[scenario])
    assert authenticate(key, token, lookup) is None
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("scenario", [
    "expired", "revoked", "future_issued", "future_activity",
])
def test_session_lifecycle_rejection(auth_fixture, scenario):
    key, token, record = auth_fixture
    now = datetime.now(timezone.utc)
    session = record.session
    changes = {
        "expired": {"expires_at": now - timedelta(seconds=1)},
        "revoked": {"revoked_at": now},
        "future_issued": {
            "issued_at": now + timedelta(minutes=5),
            "last_activity_at": now + timedelta(minutes=5),
        },
        "future_activity": {
            "last_activity_at": now + timedelta(minutes=5),
        },
    }
    session = replace(session, **changes[scenario])
    lookup = FakeIdentityLookup(replace(record, session=session))
    assert authenticate(key, token, lookup) is None
    assert lookup.calls == [(USER_ID, SESSION_ID)]


def test_token_expires_during_lookup(auth_fixture, monkeypatch):
    import backend.auth.trusted_principal_candidate as provider
    key, token, record = auth_fixture
    claims = jwt.decode(token, options={"verify_signature": False})
    expires = datetime.fromtimestamp(claims["exp"], timezone.utc)
    original = provider._validated_claims
    clock = [datetime.now(timezone.utc)]
    results = []

    def validate(claims, ignored_now):
        result = original(claims, clock[0])
        results.append(result)
        return result

    lookup = FakeIdentityLookup(record)

    def delayed_lookup(**kwargs):
        result = lookup(**kwargs)
        clock[0] = expires
        return result

    monkeypatch.setattr(provider, "_validated_claims", validate)
    assert authenticate(key, token, delayed_lookup) is None
    assert lookup.calls == [(USER_ID, SESSION_ID)]
    assert results == [(USER_ID, SESSION_ID, REVISION), None]


@pytest.mark.parametrize("status", [
    AccountStatus.PENDING, AccountStatus.SUSPENDED,
    AccountStatus.DISABLED, None, "ACTIVE",
    "UNKNOWN", "", True, 1, [], {},
])
def test_ineligible_account_status(auth_fixture, status):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(
        replace(record, account_status=status)
    )
    assert authenticate(key, token, lookup) is None
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("roles", [
    (), None, [], [Role.ADMIN], Role.ADMIN,
    (Role.ADMIN, Role.ADMIN),
    (Role.ADMIN, Role.SUBADMIN),
    (Role.VENDOR, Role.DRIVER),
    tuple(Role),
    ("ADMIN",), ("UNKNOWN",), ("",),
    (None,), (True,), (1,), ({},),
    (Role.ADMIN, "UNKNOWN"),
])
def test_invalid_account_roles(auth_fixture, roles):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(replace(record, roles=roles))
    assert authenticate(key, token, lookup) is None
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("revisions", [
    (6, 7, 7), (8, 7, 7),
    (7, 6, 7), (7, 8, 7),
    (7, 7, 6), (7, 7, 8),
    (6, 6, 7), (6, 7, 6),
    (7, 6, 6), (6, 7, 8),
])
def test_authorization_revision_mismatch(auth_fixture, revisions):
    key, token, record = auth_fixture
    jwt_rev, account_rev, session_rev = revisions
    token = modified_token(key, token, authz_rev=jwt_rev)
    session = replace(record.session, authorization_revision=session_rev)
    record = replace(record, current_revision=account_rev, session=session)
    lookup = FakeIdentityLookup(record)
    assert authenticate(key, token, lookup) is None
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("revision", [
    None, True, False, 0, -1, -100,
    "", "7", "invalid", 7.0, 7.5, [], {},
    18446744073709551616, 10 ** 100,
    float("inf"), float("-inf"), float("nan"),
])
def test_malformed_trusted_revision(auth_fixture, revision):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(
        replace(record, current_revision=revision)
    )
    assert authenticate(key, token, lookup) is None
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("revision", [1, 18446744073709551615])
def test_valid_revision_boundary(auth_fixture, revision):
    key, token, record = auth_fixture
    session = replace(record.session, authorization_revision=revision)
    record = replace(record, current_revision=revision, session=session)
    token = modified_token(key, token, authz_rev=revision)
    lookup = FakeIdentityLookup(record)
    principal = authenticate(key, token, lookup)
    assert type(principal) is AuthorizationPrincipal
    assert principal.user_id == USER_ID
    assert principal.role is Role.ADMIN
    assert principal.session.authorization_revision == revision
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("revision", [
    None, True, False, 0, -1, -100,
    "", "7", "invalid", 7.0, 7.5, [], {},
    18446744073709551616, 10 ** 100,
    float("inf"), float("-inf"), float("nan"),
])
def test_malformed_session_revision(auth_fixture, revision):
    key, token, record = auth_fixture
    session = replace(record.session)
    object.__setattr__(session, "authorization_revision", revision)
    lookup = FakeIdentityLookup(replace(record, session=session))
    assert authenticate(key, token, lookup) is None
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("role", [
    Role.SUBADMIN, Role.VENDOR, Role.DRIVER, Role.TECHNICIAN,
])
@pytest.mark.parametrize("claims", [
    {"role": "ADMIN"},
    {"roles": ["ADMIN"]},
    {"is_admin": True},
    {"permissions": ["*"], "scope": "admin"},
    {"role": "ADMIN", "roles": ["ADMIN"], "is_admin": True},
])
def test_jwt_privilege_escalation_prevented(auth_fixture, role, claims):
    key, token, record = auth_fixture
    lookup = FakeIdentityLookup(replace(record, roles=(role,)))
    token = modified_token(key, token, **claims)
    principal = authenticate(key, token, lookup)
    assert type(principal) is AuthorizationPrincipal
    assert principal.role is role
    assert principal.user_id == USER_ID
    assert lookup.calls == [(USER_ID, SESSION_ID)]


@pytest.mark.parametrize("error_type", [
    ConnectionError, TimeoutError, OSError,
    RuntimeError, ValueError, TypeError,
])
def test_identity_lookup_failure_propagates(auth_fixture, error_type):
    key, token, record = auth_fixture
    error = error_type("Synthetic identity lookup failure")
    calls = []

    def failing_lookup(*, user_id, session_id):
        calls.append((user_id, session_id))
        raise error

    with pytest.raises(error_type) as caught:
        authenticate(key, token, failing_lookup)
    assert caught.value is error
    assert calls == [(USER_ID, SESSION_ID)]
