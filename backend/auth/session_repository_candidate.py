"""GETMAN isolated authentication repository candidate.

No engine creation, database connection, or application wiring.
A session factory must be explicitly injected.
"""

from datetime import datetime, timezone
import hashlib
import hmac

from sqlalchemy import text
from backend.auth.auth_user_lock import acquire_user_lock

from backend.auth.session_lifecycle_candidate import (
    SessionRecord,
    RefreshTokenRecord,
)
from backend.auth.refresh_rotation_candidate import (
    parse_refresh_token,
    RotationResult,
    rotate_refresh_token,
)


class AuthenticationRepositoryError(RuntimeError):
    pass


def _utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _require_now(value):
    if (
        type(value) is not datetime
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError("Timezone-aware datetime required")


def _mapping(result):
    return result.mappings().first()


class AuthenticationRepository:
    """Transaction-controlled authentication repository."""

    def __init__(self, session_factory):
        if not callable(session_factory):
            raise ValueError("Explicit session factory required")

        self._session_factory = session_factory

    def _session_record(self, row):
        if row is None:
            return None

        return SessionRecord(
            session_id=row["session_id"],
            user_id=row["user_id"],
            issued_at=_utc(row["issued_at"]),
            expires_at=_utc(row["expires_at"]),
            last_activity_at=_utc(row["last_activity_at"]),
            authorization_revision=row["authorization_revision"],
            revoked_at=(
                _utc(row["revoked_at"])
                if row["revoked_at"] is not None
                else None
            ),
        )

    def _token_record(self, row):
        if row is None:
            return None

        return RefreshTokenRecord(
            token_id=row["token_id"],
            session_id=row["session_id"],
            token_hash=row["token_hash"],
            issued_at=_utc(row["issued_at"]),
            expires_at=_utc(row["expires_at"]),
            consumed_at=(
                _utc(row["consumed_at"])
                if row["consumed_at"] is not None
                else None
            ),
            revoked_at=(
                _utc(row["revoked_at"])
                if row["revoked_at"] is not None
                else None
            ),
            replaced_by_token_id=row["replaced_by_token_id"],
        )


    def _authorize_refresh_source(
        self,
        db,
        *,
        session_row,
        user_id,
        account_status,
        roles,
        current_revision,
    ):
        """Revalidate the original session source before rotation."""

        from backend.auth.session_binding import (
            parse_session_binding,
        )
        from backend.auth.session_source_runtime import (
            authorize_bound_session,
        )

        try:
            if session_row["user_id"] != user_id:
                return False

            if (
                session_row["authorization_revision"]
                != current_revision
            ):
                return False

            if session_row["revoked_at"] is not None:
                return False

            binding = parse_session_binding(
                session_row["identity_source"],
                session_row["external_user_id"],
                session_row["external_role"],
            )

            if binding is None:
                return False

            return authorize_bound_session(
                db,
                binding=binding,
                user_id=user_id,
                account_status=account_status,
                roles=tuple(roles),
                revision=current_revision,
            ) is True

        except Exception:
            return False

    def rotate_refresh_token(
        self,
        raw_token,
        *,
        now,
        lifetime_seconds,
    ):
        """Rotate atomically; return only after transaction completion."""

        _require_now(now)

        parsed = parse_refresh_token(raw_token)
        if parsed is None:
            return None

        token_id, secret = parsed

        result = None

        with self._session_factory.begin() as db:

            # Preliminary non-locking lookup.
            # Used only to determine the identity and lock sequence.

            token_hint = _mapping(db.execute(
                text("""
                    SELECT session_id
                    FROM auth_refresh_tokens
                    WHERE token_id = :token_id
                """),
                {"token_id": token_id},
            ))

            if token_hint is None:
                return None

            session_hint = _mapping(db.execute(
                text("""
                    SELECT user_id
                    FROM auth_sessions
                    WHERE session_id = :session_id
                """),
                {"session_id": token_hint["session_id"]},
            ))

            if session_hint is None:
                return None

            user_id = session_hint["user_id"]
            session_id = token_hint["session_id"]

            # Global lock order:
            # 1. Dedicated authentication user lock
            # 2. Session
            # 3. Refresh token
            acquire_user_lock(db, user_id)

            revision_row = _mapping(db.execute(
                text("""
                    SELECT authorization_revision
                    FROM auth_user_revisions
                    WHERE user_id = :user_id
                """),
                {"user_id": user_id},
            ))

            if revision_row is None:
                return None

            session_row = _mapping(db.execute(
                text("""
                    SELECT *
                    FROM auth_sessions
                    WHERE session_id = :session_id
                      AND user_id = :user_id
                    FOR UPDATE
                """),
                {
                    "session_id": session_id,
                    "user_id": user_id,
                },
            ))

            if session_row is None:
                return None

            token_row = _mapping(db.execute(
                text("""
                    SELECT *
                    FROM auth_refresh_tokens
                    WHERE token_id = :token_id
                      AND session_id = :session_id
                    FOR UPDATE
                """),
                {
                    "token_id": token_id,
                    "session_id": session_id,
                },
            ))

            if token_row is None:
                return None

            session = self._session_record(session_row)
            token = self._token_record(token_row)

            current_revision = revision_row[
                "authorization_revision"
            ]

            # A consumed valid token indicates possible replay.
            # The pure policy verifies the token secret before
            # requesting session-wide revocation.

            result = rotate_refresh_token(
                raw_token,
                token,
                session,
                now,
                current_revision,
                lifetime_seconds,
            )

            if result.status == "REPLAY_DETECTED":

                session_result = db.execute(
                    text("""
                        UPDATE auth_sessions
                        SET revoked_at = :now
                        WHERE session_id = :session_id
                          AND revoked_at IS NULL
                    """),
                    {
                        "now": now.astimezone(timezone.utc).replace(
                            tzinfo=None
                        ),
                        "session_id": session_id,
                    },
                )

                expected = 1 if session.revoked_at is None else 0
                if session_result.rowcount != expected:
                    raise AuthenticationRepositoryError(
                        "Replay session revocation conflict"
                    )

                token_result = db.execute(
                    text("""
                        UPDATE auth_refresh_tokens
                        SET revoked_at = :now
                        WHERE session_id = :session_id
                          AND consumed_at IS NULL
                          AND revoked_at IS NULL
                    """),
                    {
                        "now": now.astimezone(timezone.utc).replace(
                            tzinfo=None
                        ),
                        "session_id": session_id,
                    },
                )

                if token_result.rowcount not in (0, 1):
                    raise AuthenticationRepositoryError(
                        "Replay token revocation conflict"
                    )

            elif result.status == "ROTATED":
                account = _mapping(db.execute(
                    text("SELECT id,status FROM users "
                         "WHERE id=:uid"),
                    {"uid": user_id},
                ))

                if account is None or account["status"] != "ACTIVE":
                    return None

                roles = db.execute(
                    text("SELECT r.code FROM user_roles ur "
                         "JOIN roles r ON r.id=ur.role_id "
                         "WHERE ur.user_id=:uid"),
                    {"uid": user_id},
                ).scalars().all()

                if not self._authorize_refresh_source(
                    db,
                    session_row=session_row,
                    user_id=user_id,
                    account_status=account["status"],
                    roles=roles,
                    current_revision=current_revision,
                ):
                    return None


                previous = result.previous_token
                replacement = result.replacement_token

                # Step 1: consume the old token.
                # This releases the unique active-session constraint.

                consumed_result = db.execute(
                    text("""
                        UPDATE auth_refresh_tokens
                        SET consumed_at = :consumed_at
                        WHERE token_id = :token_id
                          AND consumed_at IS NULL
                          AND revoked_at IS NULL
                    """),
                    {
                        "consumed_at": previous.consumed_at.astimezone(
                            timezone.utc
                        ).replace(tzinfo=None),
                        "token_id": previous.token_id,
                    },
                )

                if consumed_result.rowcount != 1:
                    raise AuthenticationRepositoryError(
                        "Refresh token consumption conflict"
                    )

                # Step 2: insert replacement before linking it.
                insert_result = db.execute(
                    text("""
                        INSERT INTO auth_refresh_tokens (
                            token_id,
                            session_id,
                            token_hash,
                            issued_at,
                            expires_at
                        )
                        VALUES (
                            :token_id,
                            :session_id,
                            :token_hash,
                            :issued_at,
                            :expires_at
                        )
                    """),
                    {
                        "token_id": replacement.token_id,
                        "session_id": replacement.session_id,
                        "token_hash": replacement.token_hash,
                        "issued_at": replacement.issued_at.astimezone(
                            timezone.utc
                        ).replace(tzinfo=None),
                        "expires_at": replacement.expires_at.astimezone(
                            timezone.utc
                        ).replace(tzinfo=None),
                    },
                )

                # Step 3: link old token to existing replacement.

                if insert_result.rowcount != 1:
                    raise AuthenticationRepositoryError(
                        "Refresh replacement insertion conflict"
                    )

                linked_result = db.execute(
                    text("""
                        UPDATE auth_refresh_tokens
                        SET replaced_by_token_id = :replacement_id
                        WHERE token_id = :token_id
                          AND consumed_at = :consumed_at
                          AND replaced_by_token_id IS NULL
                    """),
                    {
                        "replacement_id": replacement.token_id,
                        "token_id": previous.token_id,
                        "consumed_at": previous.consumed_at.astimezone(
                            timezone.utc
                        ).replace(tzinfo=None),
                    },
                )

                if linked_result.rowcount != 1:
                    raise AuthenticationRepositoryError(
                        "Refresh replacement linking conflict"
                    )

                # Step 4: update activity only when it advances.
                if (
                    _utc(result.session.last_activity_at)
                    > _utc(session.last_activity_at)
                ):
                    activity_result = db.execute(
                        text("""
                            UPDATE auth_sessions
                            SET last_activity_at = :last_activity_at
                            WHERE session_id = :session_id
                              AND revoked_at IS NULL
                        """),
                        {
                            "last_activity_at":
                                result.session.last_activity_at.astimezone(
                                    timezone.utc
                                ).replace(tzinfo=None),
                            "session_id": session_id,
                        },
                    )

                    if activity_result.rowcount != 1:
                        raise AuthenticationRepositoryError(
                            "Session activity update conflict"
                        )

            elif (
                result.status == "REJECTED"
                and token.consumed_at is None
                and token.revoked_at is None
                and _utc(token.expires_at) <= now.astimezone(timezone.utc)
                and hmac.compare_digest(
                    hashlib.sha256(secret.encode("ascii")).hexdigest(),
                    token.token_hash,
                )
            ):
                # Expired tokens must not block future sessions.

                cleanup_result = db.execute(
                    text("""
                        UPDATE auth_refresh_tokens
                        SET revoked_at = :now
                        WHERE token_id = :token_id
                          AND consumed_at IS NULL
                          AND revoked_at IS NULL
                    """),
                    {
                        "now": now.astimezone(timezone.utc).replace(
                            tzinfo=None
                        ),
                        "token_id": token_id,
                    },
                )

                if cleanup_result.rowcount != 1:
                    raise AuthenticationRepositoryError(
                        "Expired token cleanup conflict"
                    )

        # Transaction context has committed before this return.
        # The replacement raw token is never returned before commit.

        return result

    def revoke_session(self, session_id, *, authenticated_user_id, now):
        """Atomically revoke a session and its active refresh tokens."""

        _require_now(now)
        if type(authenticated_user_id) is not int or authenticated_user_id <= 0:
            return False

        if type(session_id) is not str or not session_id:
            return False

        with self._session_factory.begin() as db:

            hint = _mapping(db.execute(
                text("""
                    SELECT user_id
                    FROM auth_sessions
                    WHERE session_id = :session_id
                """),
                {"session_id": session_id},
            ))

            if hint is None or hint["user_id"] != authenticated_user_id:
                return False

            acquire_user_lock(db, authenticated_user_id)

            revision = _mapping(db.execute(
                text("""
                    SELECT authorization_revision
                    FROM auth_user_revisions
                    WHERE user_id = :user_id
                """),
                {"user_id": hint["user_id"]},
            ))

            if revision is None:
                return False

            session = _mapping(db.execute(
                text("""
                    SELECT session_id, user_id, revoked_at
                    FROM auth_sessions
                    WHERE session_id = :session_id
                    FOR UPDATE
                """),
                {"session_id": session_id},
            ))

            if session is None:
                return False

            if (session["user_id"] != authenticated_user_id
                    or session["session_id"] != session_id):
                raise AuthenticationRepositoryError(
                    "Logout locked session ownership conflict"
                )

            if session["revoked_at"] is not None:
                return True

            session_result = db.execute(
                text("""
                    UPDATE auth_sessions
                    SET revoked_at = :now
                    WHERE session_id = :session_id
                      AND revoked_at IS NULL
                """),
                {
                    "now": now.astimezone(timezone.utc).replace(
                        tzinfo=None
                    ),
                    "session_id": session_id,
                },
            )

            if session_result.rowcount != 1:
                raise AuthenticationRepositoryError(
                    "Logout session revocation conflict"
                )

            token_result = db.execute(
                text("""
                    UPDATE auth_refresh_tokens
                    SET revoked_at = :now
                    WHERE session_id = :session_id
                      AND consumed_at IS NULL
                      AND revoked_at IS NULL
                """),
                {
                    "now": now.astimezone(timezone.utc).replace(
                        tzinfo=None
                    ),
                    "session_id": session_id,
                },
            )

            if token_result.rowcount not in (0, 1):
                raise AuthenticationRepositoryError(
                    "Logout token revocation conflict"
                )

        return True
