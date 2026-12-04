"""GETMAN common session issuance candidate."""

from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy import text
from backend.auth.session_binding import SessionBinding

from backend.auth.auth_config import (
    signing_key,
    auth_config,
)
from backend.auth.jwt_candidate import issue_access_token
from backend.auth.session_lifecycle_candidate import SessionRecord
from backend.auth.refresh_rotation_candidate import create_refresh_token


MAX_ID = (1 << 64) - 1


def issue_authenticated_session(conn, *, uid, revision, binding):

    if conn.in_transaction() is not True:
        raise RuntimeError("Active transaction required")

    if type(uid) is not int or not 1 <= uid <= MAX_ID:
        raise ValueError("Invalid authenticated identity")

    if type(revision) is not int or not 1 <= revision <= MAX_ID:
        raise ValueError("Invalid authorization revision")

    if type(binding) is not SessionBinding:
        raise ValueError("Valid session binding required")

    now = datetime.now(timezone.utc)

    sid = secrets.token_urlsafe(32)

    session = SessionRecord(
        sid,
        uid,
        now,
        now + timedelta(hours=8),
        now,
        revision,
    )

    record, raw = create_refresh_token(
        session,
        now,
        revision,
    )

    conn.execute(
        text("""
            INSERT INTO auth_sessions (
                session_id,user_id,issued_at,expires_at,
                last_activity_at,authorization_revision,
                identity_source,external_user_id,external_role
            )
            VALUES (:s,:u,:n,:e,:n,:r,:src,:ext,:role)
        """),
        dict(
            s=sid,
            u=uid,
            n=now.replace(tzinfo=None),
            e=session.expires_at.replace(tzinfo=None),
            r=revision,
            src=binding.identity_source,
            ext=binding.external_user_id,
            role=binding.external_role,
        ),
    )

    conn.execute(
        text("""
            INSERT INTO auth_refresh_tokens (
                token_id,session_id,token_hash,
                issued_at,expires_at
            )
            VALUES (:t,:s,:h,:n,:e)
        """),
        dict(
            t=record.token_id,
            s=sid,
            h=record.token_hash,
            n=now.replace(tzinfo=None),
            e=record.expires_at.replace(tzinfo=None),
        ),
    )

    config = auth_config()

    access = issue_access_token(
        private_key=signing_key(),
        key_id=config.key_id,
        issuer=config.issuer,
        audience=config.audience,
        subject=str(uid),
        session_id=sid,
        authorization_revision=revision,
    )

    return dict(
        access_token=access,
        refresh_token=raw,
        token_type="bearer",
        expires_in=900,
    )
