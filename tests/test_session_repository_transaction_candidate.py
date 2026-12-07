"""Offline authentication repository transaction tests."""

from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend.auth.session_lifecycle_candidate import SessionRecord
from backend.auth.refresh_rotation_candidate import create_refresh_token
from backend.auth.session_repository_candidate import (
    AuthenticationRepository,
    AuthenticationRepositoryError,
)

NOW = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)


class FakeResult:
    def __init__(self, row=None, rowcount=1):
        self.row = row
        self.rowcount = rowcount

    def mappings(self):
        return self

    def first(self):
        return self.row

    def scalar_one_or_none(self):
        if self.row is None:
            return None
        assert len(self.row) == 1
        return next(iter(self.row.values()))

    def scalars(self):
        return self

    def all(self):
        if self.row is None:
            return []
        if isinstance(self.row, list):
            return self.row
        return [self.row]


class FakeDatabase:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.security_calls = []
        self.all_calls = []
        self._active_transaction = False
        self.lock_available = True
        self.account_status = "ACTIVE"
        self.account_roles = ["ADMIN"]
        self.external_links = []
        self.locked_user = None

    def in_transaction(self):
        return self._active_transaction

    @contextmanager
    def transaction(self):
        assert not self._active_transaction
        self._active_transaction = True
        self.locked_user = None
        try:
            yield self
        finally:
            self._active_transaction = False
            self.locked_user = None

    def execute(self, statement, parameters=None):
        assert self.in_transaction(), "SQL outside transaction"

        sql = " ".join(str(statement).split())
        upper = sql.upper()
        self.all_calls.append((sql, parameters))

        if "FROM AUTH_USER_LOCKS" in upper:
            assert upper.startswith("SELECT")
            assert "FOR UPDATE" in upper
            uid = parameters["uid"]
            assert type(uid) is int and uid == 100
            self.security_calls.append((sql, parameters))
            if not self.lock_available:
                return FakeResult()
            self.locked_user = uid
            return FakeResult({"user_id": uid})

        if upper.startswith("SELECT ID,STATUS FROM USERS"):
            assert self.locked_user == parameters["uid"]
            self.security_calls.append((sql, parameters))
            return FakeResult({
                "id": parameters["uid"],
                "status": self.account_status,
            })

        if "FROM USER_ROLES UR" in upper:
            assert self.locked_user == parameters["uid"]
            self.security_calls.append((sql, parameters))
            return FakeResult(list(self.account_roles))

        if "FROM AUTH_EXTERNAL_IDENTITIES" in upper:
            assert self.locked_user == 100
            assert upper.startswith("SELECT")
            self.security_calls.append((sql, parameters))
            return FakeResult(list(self.external_links))

        if upper.startswith(("UPDATE", "INSERT", "DELETE")):
            assert self.locked_user == 100, "Write without user lock"

        self.calls.append((str(statement), parameters))
        assert self.responses, "Unexpected SQL operation"
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class FakeSessionFactory:
    def __init__(self, database):
        self.database = database
        self.events = []

    def __call__(self):
        raise AssertionError("Unexpected direct session creation")

    @contextmanager
    def begin(self):
        self.events.append("BEGIN")
        try:
            with self.database.transaction():
                yield self.database
        except BaseException:
            self.events.append("ROLLBACK")
            raise
        else:
            self.events.append("COMMIT")


def database_row(record):
    row = {
        key: value.astimezone(timezone.utc).replace(tzinfo=None)
        if isinstance(value, datetime) else value
        for key, value in asdict(record).items()
    }
    if isinstance(record, SessionRecord):
        row.update(
            identity_source="LOCAL",
            external_user_id=None,
            external_role=None,
        )
    return row


def rotation_fixture():
    session = SessionRecord(
        session_id="synthetic-session-001",
        user_id=100,
        issued_at=NOW - timedelta(hours=1),
        expires_at=NOW + timedelta(days=7),
        last_activity_at=NOW - timedelta(minutes=5),
        authorization_revision=1,
    )
    token, raw = create_refresh_token(session, NOW, 1)
    responses = [
        FakeResult({"session_id": session.session_id}),
        FakeResult({"user_id": session.user_id}),
        FakeResult({"authorization_revision": 1}),
        FakeResult(database_row(session)),
        FakeResult(database_row(token)),
    ]
    return session, token, raw, responses


@pytest.mark.parametrize("role", ["ADMIN", "SUBADMIN"])
def test_successful_rotation_transaction(role):
    session, token, raw, responses = rotation_fixture()
    db = FakeDatabase(responses + [FakeResult() for _ in range(4)])
    db.account_roles = [role]
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW + timedelta(minutes=1), lifetime_seconds=3600
    )
    assert result.status == "ROTATED"
    assert factory.events == ["BEGIN", "COMMIT"]
    assert not db.responses
    assert len(db.calls) == 9
    sql = [" ".join(s.split()) for s, _ in db.calls]
    assert "FROM auth_user_revisions" in sql[2]
    assert "FROM auth_sessions" in sql[3]
    assert "FROM auth_refresh_tokens" in sql[4]
    assert all("FOR UPDATE" in s for s in sql[3:5])
    full_sql = [s.upper() for s, _ in db.all_calls]
    lock_index = next(
        i for i, s in enumerate(full_sql)
        if "FROM AUTH_USER_LOCKS" in s
    )
    revision_index = next(
        i for i, s in enumerate(full_sql)
        if "FROM AUTH_USER_REVISIONS" in s
    )
    assert lock_index < revision_index
    assert "FOR UPDATE" in full_sql[lock_index]
    assert not db.in_transaction()
    assert len(db.security_calls) == 4
    assert "SET consumed_at" in sql[5]
    assert "INSERT INTO auth_refresh_tokens" in sql[6]
    assert "SET replaced_by_token_id" in sql[7]
    assert "SET last_activity_at" in sql[8]
    assert db.calls[6][1]["token_hash"] == result.replacement_token.token_hash
    assert db.calls[7][1]["replacement_id"] == result.replacement_token.token_id
    assert result.raw_token != raw
    for _, params in db.calls:
        assert raw.split(".")[2] not in repr(params)
        assert result.raw_token.split(".")[2] not in repr(params)


@pytest.mark.parametrize("failure_index", [0, 1, 2, 3],
    ids=["consume", "insert", "link", "activity"])
def test_rotation_write_failure_rolls_back(failure_index):
    session, token, raw, responses = rotation_fixture()
    failure = RuntimeError("Synthetic write failure")
    writes = [FakeResult() for _ in range(failure_index)]
    writes.append(failure)
    db = FakeDatabase(responses + writes)
    factory = FakeSessionFactory(db)
    repo = AuthenticationRepository(factory)

    with pytest.raises(RuntimeError) as caught:
        repo.rotate_refresh_token(
            raw, now=NOW + timedelta(minutes=1),
            lifetime_seconds=3600,
        )

    assert caught.value is failure
    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == 6 + failure_index
    assert not db.responses
    assert "COMMIT" not in factory.events


@pytest.mark.parametrize("index", [0, 2, 3],
    ids=["consume", "link", "activity"])
@pytest.mark.parametrize("rowcount", [0, 2])
def test_rotation_rowcount_conflict(index, rowcount):
    session, token, raw, responses = rotation_fixture()
    writes = [FakeResult() for _ in range(index)]
    writes.append(FakeResult(rowcount=rowcount))
    db = FakeDatabase(responses + writes)
    factory = FakeSessionFactory(db)

    with pytest.raises(AuthenticationRepositoryError):
        AuthenticationRepository(factory).rotate_refresh_token(
            raw, now=NOW + timedelta(minutes=1),
            lifetime_seconds=3600,
        )

    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == 6 + index
    assert not db.responses


def test_commit_failure_prevents_token_return():
    session, token, raw, responses = rotation_fixture()
    db = FakeDatabase(responses + [FakeResult() for _ in range(4)])
    failure = RuntimeError("Synthetic commit failure")

    class CommitFailingFactory(FakeSessionFactory):
        @contextmanager
        def begin(self):
            self.events.append("BEGIN")
            with self.database.transaction():
                yield self.database
            self.events.append("COMMIT_ATTEMPT")
            raise failure

    factory = CommitFailingFactory(db)
    with pytest.raises(RuntimeError) as caught:
        AuthenticationRepository(factory).rotate_refresh_token(
            raw, now=NOW + timedelta(minutes=1),
            lifetime_seconds=3600,
        )

    assert caught.value is failure
    assert factory.events == ["BEGIN", "COMMIT_ATTEMPT"]
    assert len(db.calls) == 9
    assert not db.responses


def test_consumed_token_replay_revokes_session():
    session, token, raw, responses = rotation_fixture()
    responses[4].row["consumed_at"] = NOW.replace(tzinfo=None)
    responses[4].row["replaced_by_token_id"] = "replacement-001"
    db = FakeDatabase(responses + [FakeResult(), FakeResult()])
    factory = FakeSessionFactory(db)
    now = NOW + timedelta(minutes=1)

    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=now, lifetime_seconds=3600
    )

    assert result.status == "REPLAY_DETECTED"
    assert result.raw_token is None
    assert result.replacement_token is None
    assert result.session.revoked_at == now
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == 7
    assert not db.responses
    sql = [" ".join(s.split()) for s, _ in db.calls]
    assert "UPDATE auth_sessions SET revoked_at" in sql[5]
    assert "UPDATE auth_refresh_tokens SET revoked_at" in sql[6]
    assert "consumed_at IS NULL" in sql[6]
    for _, params in db.calls[5:]:
        assert params["session_id"] == session.session_id
        assert params["now"] == now.replace(tzinfo=None)


def test_wrong_secret_cannot_trigger_replay_revocation():
    session, token, raw, responses = rotation_fixture()
    responses[4].row["consumed_at"] = NOW.replace(tzinfo=None)
    responses[4].row["replaced_by_token_id"] = "replacement-001"
    wrong = raw.rsplit(".", 1)[0] + ".incorrect-secret"
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).rotate_refresh_token(
        wrong, now=NOW + timedelta(minutes=1), lifetime_seconds=3600
    )
    assert result.status == "REJECTED"
    assert result.raw_token is None
    assert result.replacement_token is None
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == 5
    assert not db.responses


@pytest.mark.parametrize("index", [0, 1], ids=["session", "tokens"])
def test_replay_revocation_failure_rolls_back(index):
    session, token, raw, responses = rotation_fixture()
    responses[4].row["consumed_at"] = NOW.replace(tzinfo=None)
    responses[4].row["replaced_by_token_id"] = "replacement-001"
    failure = RuntimeError("Synthetic revocation failure")
    db = FakeDatabase(responses + [FakeResult()] * index + [failure])
    factory = FakeSessionFactory(db)
    with pytest.raises(RuntimeError) as caught:
        AuthenticationRepository(factory).rotate_refresh_token(
            raw, now=NOW + timedelta(minutes=1), lifetime_seconds=3600
        )
    assert caught.value is failure
    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == 6 + index
    assert not db.responses


@pytest.mark.parametrize("index", range(5), ids=[
    "token-locator", "session-locator", "user-revision",
    "locked-session", "locked-token",
])
def test_missing_record_rejects_rotation(index):
    session, token, raw, responses = rotation_fixture()
    db = FakeDatabase(responses[:index] + [FakeResult(row=None)])
    factory = FakeSessionFactory(db)

    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW + timedelta(minutes=1),
        lifetime_seconds=3600,
    )

    assert result is None
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == index + 1
    assert not db.responses
    for statement, _ in db.calls:
        assert statement.strip().upper().startswith("SELECT")


@pytest.mark.parametrize("raw", [
    None, 123, "", "invalid", "wrong.id.secret",
    "getman_rt1..secret", "x" * 513,
])
def test_invalid_token_avoids_transaction(raw):
    db = FakeDatabase([])
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW, lifetime_seconds=3600
    )
    assert result is None
    assert factory.events == []
    assert db.calls == []


def test_stale_authorization_revision_rejects_rotation():
    session, token, raw, responses = rotation_fixture()
    responses[2].row["authorization_revision"] = 2
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW + timedelta(minutes=1), lifetime_seconds=3600
    )
    assert result.status == "REJECTED"
    assert result.raw_token is None
    assert result.replacement_token is None
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == 5
    assert not db.responses
    assert all(s.strip().upper().startswith("SELECT")
               for s, _ in db.calls)


def test_competing_refresh_observes_consumed_token():
    session, token, raw, responses = rotation_fixture()
    now = NOW + timedelta(minutes=1)
    db1 = FakeDatabase(responses + [FakeResult() for _ in range(4)])
    factory1 = FakeSessionFactory(db1)
    first = AuthenticationRepository(factory1).rotate_refresh_token(
        raw, now=now, lifetime_seconds=3600
    )
    assert first.status == "ROTATED"
    assert first.raw_token is not None
    assert factory1.events == ["BEGIN", "COMMIT"]

    responses[3] = FakeResult(database_row(first.session))
    responses[4] = FakeResult(database_row(first.previous_token))
    db2 = FakeDatabase(responses + [FakeResult(), FakeResult()])
    factory2 = FakeSessionFactory(db2)
    second = AuthenticationRepository(factory2).rotate_refresh_token(
        raw, now=now + timedelta(seconds=1), lifetime_seconds=3600
    )
    assert second.status == "REPLAY_DETECTED"
    assert second.raw_token is None
    assert second.replacement_token is None
    assert second.session.revoked_at == now + timedelta(seconds=1)
    assert factory2.events == ["BEGIN", "COMMIT"]
    assert len(db2.calls) == 7
    assert not db2.responses
    assert all("INSERT" not in s.upper() for s, _ in db2.calls)


def test_logout_revokes_session_and_active_tokens():
    session, token, raw, responses = rotation_fixture()
    now = NOW + timedelta(minutes=1)
    db = FakeDatabase([
        FakeResult({"user_id": session.user_id}),
        FakeResult({"authorization_revision": 1}),
        FakeResult({"session_id": session.session_id,
                    "user_id": session.user_id,
                    "revoked_at": None}),
        FakeResult(),
        FakeResult(),
    ])
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).revoke_session(
        session.session_id, authenticated_user_id=session.user_id, now=now
    )
    assert result is True
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == 5
    assert not db.responses
    sql = [" ".join(s.split()) for s, _ in db.calls]
    assert "FROM auth_user_revisions" in sql[1]
    assert "FROM auth_sessions" in sql[2]
    assert "FOR UPDATE" in sql[2]
    assert len(db.security_calls) == 1
    assert "FOR UPDATE" in db.security_calls[0][0]
    assert not db.in_transaction()
    assert "UPDATE auth_sessions SET revoked_at" in sql[3]
    assert "UPDATE auth_refresh_tokens SET revoked_at" in sql[4]
    assert "consumed_at IS NULL" in sql[4]
    assert "revoked_at IS NULL" in sql[4]
    for _, params in db.calls[3:]:
        assert params["session_id"] == session.session_id
    assert all("DELETE" not in s.upper() for s in sql)


@pytest.mark.parametrize("missing", [None, 0, 1, 2],
    ids=["already-revoked", "session-locator", "revision", "locked-session"])
def test_logout_idempotency_and_missing_records(missing):
    session, token, raw, responses = rotation_fixture()
    rows = [
        FakeResult({"user_id": session.user_id}),
        FakeResult({"authorization_revision": 1}),
        FakeResult({"session_id": session.session_id,
                    "user_id": session.user_id,
                    "revoked_at": NOW.replace(tzinfo=None)}),
    ]
    if missing is not None:
        rows = rows[:missing] + [FakeResult(row=None)]
    db = FakeDatabase(rows)
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).revoke_session(
        session.session_id, authenticated_user_id=session.user_id, now=NOW + timedelta(minutes=1)
    )
    assert result is (missing is None)
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == len(rows)
    assert not db.responses
    assert all(s.strip().upper().startswith("SELECT")
               for s, _ in db.calls)


@pytest.mark.parametrize("index", [0, 1], ids=["session", "tokens"])
def test_logout_write_failure_rolls_back(index):
    session, token, raw, responses = rotation_fixture()
    rows = [
        FakeResult({"user_id": session.user_id}),
        FakeResult({"authorization_revision": 1}),
        FakeResult({"session_id": session.session_id,
                    "user_id": session.user_id,
                    "revoked_at": None}),
    ]
    failure = RuntimeError("Synthetic logout failure")
    db = FakeDatabase(rows + [FakeResult()] * index + [failure])
    factory = FakeSessionFactory(db)

    with pytest.raises(RuntimeError) as caught:
        AuthenticationRepository(factory).revoke_session(
            session.session_id, authenticated_user_id=session.user_id, now=NOW + timedelta(minutes=1)
        )

    assert caught.value is failure
    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == 4 + index
    assert not db.responses
    assert "COMMIT" not in factory.events


@pytest.mark.parametrize("raw", [
    "getman_rt1.id.",
    "getman_rt1.\u00e9.secret",
    "getman_rt1.id.\u00e9",
    "getman_rt1.id space.secret",
    "getman_rt1.id.secret space",
    "getman_rt1.id.secret!",
    "getman_rt1.id.secret.extra",
    "getman_rt1." + "a" * 129 + ".secret",
], ids=[
    "empty-secret", "unicode-id", "unicode-secret",
    "id-whitespace", "secret-whitespace",
    "invalid-character", "extra-segment", "oversized-id",
])
def test_strict_token_format_rejects_before_transaction(raw):
    db = FakeDatabase([])
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW, lifetime_seconds=3600
    )
    assert result is None
    assert factory.events == []
    assert db.calls == []


@pytest.mark.parametrize("correct_secret", [True, False],
    ids=["correct-secret", "incorrect-secret"])
def test_expired_token_cleanup_requires_valid_secret(correct_secret):
    session, token, raw, responses = rotation_fixture()
    row = database_row(token)
    row["issued_at"] = (NOW - timedelta(minutes=2)).replace(tzinfo=None)
    row["expires_at"] = (NOW - timedelta(seconds=1)).replace(tzinfo=None)
    responses[-1] = FakeResult(row)
    if correct_secret:
        responses.append(FakeResult())
    else:
        raw = raw.rsplit(".", 1)[0] + ".incorrect_secret"
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW, lifetime_seconds=3600
    )
    assert result.status == "REJECTED"
    assert result.raw_token is None
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == (6 if correct_secret else 5)
    assert not db.responses


@pytest.mark.parametrize("mode", ["write-failure", "zero-rows", "two-rows"])
def test_expired_cleanup_transaction_protection(mode):
    session, token, raw, responses = rotation_fixture()
    row = database_row(token)
    row["issued_at"] = (NOW - timedelta(minutes=2)).replace(tzinfo=None)
    row["expires_at"] = (NOW - timedelta(seconds=1)).replace(tzinfo=None)
    responses[-1] = FakeResult(row)
    failure = RuntimeError("Synthetic cleanup failure")
    responses.append({
        "write-failure": failure,
        "zero-rows": FakeResult(rowcount=0),
        "two-rows": FakeResult(rowcount=2),
    }[mode])
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    error = RuntimeError if mode == "write-failure" else AuthenticationRepositoryError
    with pytest.raises(error) as caught:
        AuthenticationRepository(factory).rotate_refresh_token(
            raw, now=NOW, lifetime_seconds=3600
        )
    if mode == "write-failure":
        assert caught.value is failure
    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == 6
    assert not db.responses


@pytest.mark.parametrize("count", [0, 2], ids=["zero-rows", "two-rows"])
def test_replacement_insert_rowcount_conflict(count):
    session, token, raw, responses = rotation_fixture()
    responses.extend([
        FakeResult(),
        FakeResult(rowcount=count),
    ])
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    with pytest.raises(AuthenticationRepositoryError):
        AuthenticationRepository(factory).rotate_refresh_token(
            raw, now=NOW, lifetime_seconds=3600
        )
    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == 7
    assert not db.responses
    assert "INSERT INTO auth_refresh_tokens" in " ".join(
        db.calls[-1][0].split()
    )


@pytest.mark.parametrize("target,count", [
    ("session", 0), ("session", 2),
    ("token", 2), ("token", -1),
])
def test_replay_revocation_rowcount_conflict(target, count):
    session, token, raw, responses = rotation_fixture()
    row = database_row(token)
    row["consumed_at"] = NOW.replace(tzinfo=None)
    responses[-1] = FakeResult(row)
    if target == "session":
        responses.append(FakeResult(rowcount=count))
    else:
        responses.extend([FakeResult(), FakeResult(rowcount=count)])
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    with pytest.raises(AuthenticationRepositoryError):
        AuthenticationRepository(factory).rotate_refresh_token(
            raw, now=NOW, lifetime_seconds=3600
        )
    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == (6 if target == "session" else 7)
    assert not db.responses


@pytest.mark.parametrize("already_revoked", [False, True])
@pytest.mark.parametrize("active_count", [0, 1])
def test_replay_valid_revocation_counts(already_revoked, active_count):
    session, token, raw, responses = rotation_fixture()
    session_row = database_row(session)
    revoked = NOW - timedelta(minutes=1) if already_revoked else None
    session_row["revoked_at"] = revoked.replace(tzinfo=None) if revoked else None
    responses[-2] = FakeResult(session_row)
    token_row = database_row(token)
    token_row["consumed_at"] = NOW.replace(tzinfo=None)
    responses[-1] = FakeResult(token_row)
    responses.extend([
        FakeResult(rowcount=0 if already_revoked else 1),
        FakeResult(rowcount=active_count),
    ])
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW, lifetime_seconds=3600
    )
    assert result.status == "REPLAY_DETECTED"
    assert result.raw_token is None
    assert result.session.revoked_at == (revoked or NOW)
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == 7
    assert not db.responses


@pytest.mark.parametrize("target,count", [
    ("session", 0), ("session", 2),
    ("token", 2), ("token", -1),
])
def test_logout_revocation_rowcount_conflict(target, count):
    session, token, raw, unused = rotation_fixture()
    responses = [
        FakeResult({"user_id": session.user_id}),
        FakeResult({"authorization_revision": 1}),
        FakeResult(database_row(session)),
    ]
    if target == "session":
        responses.append(FakeResult(rowcount=count))
    else:
        responses.extend([FakeResult(), FakeResult(rowcount=count)])
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    with pytest.raises(AuthenticationRepositoryError):
        AuthenticationRepository(factory).revoke_session(
            session.session_id, authenticated_user_id=session.user_id, now=NOW
        )
    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == (4 if target == "session" else 5)
    assert not db.responses


@pytest.mark.parametrize("active_count", [0, 1])
def test_logout_valid_revocation_counts(active_count):
    session, token, raw, unused = rotation_fixture()
    responses = [
        FakeResult({"user_id": session.user_id}),
        FakeResult({"authorization_revision": 1}),
        FakeResult(database_row(session)),
        FakeResult(rowcount=1),
        FakeResult(rowcount=active_count),
    ]
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).revoke_session(
        session.session_id, authenticated_user_id=session.user_id, now=NOW
    )
    assert result is True
    assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == 5
    assert not db.responses
    assert "AND revoked_at IS NULL" in " ".join(
        db.calls[3][0].split()
    )


@pytest.mark.parametrize("revoked", [False, True])
@pytest.mark.parametrize("mismatch", ["locator", "locked"])
def test_logout_rejects_wrong_owner(revoked, mismatch):
    session, token, raw, unused = rotation_fixture()
    owner = session.user_id
    other = owner + 1
    row = database_row(session)
    row["revoked_at"] = NOW.replace(tzinfo=None) if revoked else None
    row["user_id"] = other
    responses = [FakeResult({
        "user_id": other if mismatch == "locator" else owner
    })]
    if mismatch == "locked":
        responses.extend([
            FakeResult({"authorization_revision": 1}),
            FakeResult(row),
        ])
    db = FakeDatabase(responses)
    factory = FakeSessionFactory(db)
    repo = AuthenticationRepository(factory)
    if mismatch == "locked":
        with pytest.raises(AuthenticationRepositoryError):
            repo.revoke_session(session.session_id,
                authenticated_user_id=owner, now=NOW)
        assert factory.events == ["BEGIN", "ROLLBACK"]
    else:
        assert repo.revoke_session(session.session_id,
            authenticated_user_id=owner, now=NOW) is False
        assert factory.events == ["BEGIN", "COMMIT"]
    assert len(db.calls) == (3 if mismatch == "locked" else 1)
    assert not db.responses
    assert all(s.strip().upper().startswith("SELECT")
               for s, _ in db.calls)


@pytest.mark.parametrize("identity", [
    None, True, False, 0, -1, "100", 100.0, "",
])
def test_logout_rejects_invalid_authenticated_identity(identity):
    session, token, raw, unused = rotation_fixture()
    db = FakeDatabase([])
    factory = FakeSessionFactory(db)
    result = AuthenticationRepository(factory).revoke_session(
        session.session_id,
        authenticated_user_id=identity,
        now=NOW,
    )
    assert result is False
    assert not factory.events
    assert not db.calls


def test_logout_requires_authenticated_identity():
    session, token, raw, unused = rotation_fixture()
    db = FakeDatabase([])
    factory = FakeSessionFactory(db)
    with pytest.raises(TypeError, match="authenticated_user_id"):
        AuthenticationRepository(factory).revoke_session(
            session.session_id, now=NOW
        )
    assert not factory.events
    assert not db.calls


@pytest.mark.parametrize("revoked", [False, True])
def test_logout_rejects_locked_session_id_mismatch(revoked):
    session, token, raw, unused = rotation_fixture()
    row = database_row(session)
    row["session_id"] = session.session_id + "-different"
    row["revoked_at"] = NOW.replace(tzinfo=None) if revoked else None
    db = FakeDatabase([
        FakeResult({"user_id": session.user_id}),
        FakeResult({"authorization_revision": 1}),
        FakeResult(row),
    ])
    factory = FakeSessionFactory(db)
    with pytest.raises(AuthenticationRepositoryError,
                       match="Logout locked session ownership conflict"):
        AuthenticationRepository(factory).revoke_session(
            session.session_id,
            authenticated_user_id=session.user_id,
            now=NOW,
        )
    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == 3
    assert not db.responses
    assert all(s.strip().upper().startswith("SELECT")
               for s, _ in db.calls)


@pytest.mark.parametrize("state", ["zero", "one", "revoked"])
def test_logout_commit_failure_prevents_success(state):
    session, token, raw, unused = rotation_fixture()
    row = database_row(session)
    if state == "revoked":
        row["revoked_at"] = NOW.replace(tzinfo=None)
    responses = [
        FakeResult({"user_id": session.user_id}),
        FakeResult({"authorization_revision": 1}),
        FakeResult(row),
    ]
    if state != "revoked":
        responses.extend([
            FakeResult(rowcount=1),
            FakeResult(rowcount=int(state == "one")),
        ])
    db = FakeDatabase(responses)
    failure = RuntimeError("Synthetic logout commit failure")

    class CommitFailingFactory(FakeSessionFactory):
        @contextmanager
        def begin(self):
            self.events.append("BEGIN")
            with self.database.transaction():
                yield self.database
            self.events.append("COMMIT_ATTEMPT")
            raise failure

    factory = CommitFailingFactory(db)
    with pytest.raises(RuntimeError) as caught:
        AuthenticationRepository(factory).revoke_session(
            session.session_id,
            authenticated_user_id=session.user_id, now=NOW)
    assert caught.value is failure
    assert factory.events == ["BEGIN", "COMMIT_ATTEMPT"]
    assert len(db.calls) == (3 if state == "revoked" else 5)
    assert not db.responses


def test_current_contract_transaction_state():
    db = FakeDatabase([])
    assert db.in_transaction() is False
    with db.transaction():
        assert db.in_transaction() is True
    assert db.in_transaction() is False

    with pytest.raises(RuntimeError):
        with db.transaction():
            assert db.in_transaction() is True
            raise RuntimeError("Synthetic rollback")
    assert db.in_transaction() is False


def test_current_contract_missing_user_lock():
    from backend.auth.auth_user_lock import AuthenticationLockError

    session, token, raw, responses = rotation_fixture()
    db = FakeDatabase(responses)
    db.lock_available = False
    factory = FakeSessionFactory(db)

    with pytest.raises(AuthenticationLockError):
        AuthenticationRepository(factory).rotate_refresh_token(
            raw, now=NOW, lifetime_seconds=3600
        )

    assert factory.events == ["BEGIN", "ROLLBACK"]
    assert len(db.calls) == 2
    assert len(db.security_calls) == 1
    assert not db.in_transaction()
    assert all(
        sql.upper().startswith("SELECT")
        for sql, _ in db.all_calls
    )


@pytest.mark.parametrize("status", [
    "PENDING", "SUSPENDED", "DISABLED",
])
def test_current_contract_inactive_account(status):
    session, token, raw, responses = rotation_fixture()
    db = FakeDatabase(responses)
    db.account_status = status
    factory = FakeSessionFactory(db)

    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW, lifetime_seconds=3600
    )

    assert result is None
    assert factory.events == ["BEGIN", "COMMIT"]
    assert not db.responses
    assert not db.in_transaction()
    assert all(
        sql.upper().startswith("SELECT")
        for sql, _ in db.all_calls
    )


@pytest.mark.parametrize("roles", [
    [], ["ADMIN", "CUSTOMER"], ["UNKNOWN"],
])
def test_current_contract_invalid_local_roles(roles):
    session, token, raw, responses = rotation_fixture()
    db = FakeDatabase(responses)
    db.account_roles = roles
    factory = FakeSessionFactory(db)

    result = AuthenticationRepository(factory).rotate_refresh_token(
        raw, now=NOW, lifetime_seconds=3600
    )

    assert result is None
    assert factory.events == ["BEGIN", "COMMIT"]
    assert not db.responses
    assert not db.in_transaction()
    assert all(
        sql.upper().startswith("SELECT")
        for sql, _ in db.all_calls
    )
