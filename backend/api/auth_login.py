from backend.auth.session_binding import SessionBinding
from backend.auth.remember_cookie import require_browser_origin, set_remember_cookie, clear_remember_cookie, browser_cookie, persistence_preference
from datetime import datetime, timedelta, timezone
from pathlib import Path
from functools import lru_cache
import secrets
from fastapi import APIRouter, HTTPException, Response, Request
from sqlalchemy import text
from backend.auth.session_issuance import issue_authenticated_session
from backend.auth.external_identity.login_request import LoginRequest
from backend.auth.external_identity.safe_login_route import SafeLoginRoute
from backend.auth.external_identity.login_protection import rate_limit_login
from backend.auth.auth_user_lock import acquire_user_lock
from backend.auth.local_identity_authority import authorize_local_identity
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from backend.auth.passwords_candidate import verify_password, hash_password
from backend.auth.jwt_candidate import issue_access_token
from backend.auth.session_lifecycle_candidate import SessionRecord
from backend.auth.refresh_rotation_candidate import create_refresh_token
router = APIRouter(
    prefix='/api/auth',
    tags=['Authentication'],
    route_class=SafeLoginRoute,
)

from backend.auth.auth_config import signing_key, auth_config

@lru_cache(maxsize=1)
def dummy_hash():
    return hash_password(secrets.token_urlsafe(32))

def denied():
    return HTTPException(401, 'Invalid credentials', headers={'Cache-Control': 'no-store'})

@router.post('/login')
def login(body: LoginRequest, response: Response, request: Request):
    started = datetime.now(timezone.utc)
    remember = request.headers.get("x-getman-session") is not None
    if remember or browser_cookie(request)[0]:
        require_browser_origin(request)
    persistent = persistence_preference(request) if remember else False
    if browser_cookie(request)[0]:
        raise HTTPException(409, "Existing browser session")
    rate_limit_login(request, body.username)
    if body.source == "AUTO":
        from backend.main import development_engine
        try:
            with development_engine().connect() as conn:
                rows = conn.execute(text("SELECT u.username,u.status,u.deleted_at,e.id AS link_id,e.status AS link_status,e.identity_source FROM users u LEFT JOIN auth_external_identities e ON e.user_id=u.id WHERE u.username=:username LIMIT 2"), {"username":body.username}).mappings().all()
            if len(rows)!=1:
                raise denied()
            row=rows[0]
            if row["username"]!=body.username or row["status"]!="ACTIVE" or row["deleted_at"] is not None:
                raise denied()
            if row["link_id"] is not None:
                if row["link_status"]!="ACTIVE" or row["identity_source"]!="DATA_LOGGER":
                    raise denied()
                source="DATA_LOGGER"
            else:
                source="LOCAL"
            body=LoginRequest(source=source,username=body.username,password=body.password)
        except HTTPException:
            raise
        except ValueError:
            raise denied() from None
        except Exception:
            raise HTTPException(503,"Authentication temporarily unavailable",headers={"Cache-Control":"no-store"}) from None
    if body.source == 'DATA_LOGGER':
        return browser_result(login_external(body, response), response, remember, started, persistent)
    if body.source != 'LOCAL':
        raise denied()
    from backend.main import development_engine
    try:
        password_bytes = body.password.encode('utf-8')
        body.username.encode('utf-8')
    except UnicodeError:
        raise denied() from None
    if len(password_bytes) > 72:
        raise denied()
    with development_engine().connect() as conn:
        row = conn.execute(text('SELECT id,password_hash,status FROM users WHERE username=:username'), {'username': body.username}).mappings().one_or_none()
    valid = verify_password(body.password, row['password_hash'] if row else dummy_hash())
    if not valid or not row or row['status'] != 'ACTIVE':
        raise denied()
    uid = row['id']
    with development_engine().execution_options(isolation_level='READ COMMITTED').begin() as conn:
        acquire_user_lock(conn, uid)
        rev = conn.execute(text('SELECT authorization_revision FROM auth_user_revisions WHERE user_id=:uid'), {'uid': uid}).scalar_one_or_none()
        current = conn.execute(text('SELECT status,password_hash FROM users WHERE id=:uid'), {'uid': uid}).mappings().one_or_none()
        roles = conn.execute(text('SELECT r.code FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=:uid'), {'uid': uid}).scalars().all()
        if not rev or not current or current['status'] != 'ACTIVE' or (current['password_hash'] != row['password_hash']) or (not authorize_local_identity(conn, uid, roles, rev)):
            raise denied()
        result = issue_authenticated_session(
            conn, uid=uid, revision=rev,
            binding=SessionBinding("LOCAL"),
        )
    response.headers['Cache-Control'] = 'no-store'
    return browser_result(result, response, remember, started, persistent)


def login_external(body, response):
    from backend.config import get_settings
    from backend.main import development_engine
    from pymysql import connect
    from pymysql.cursors import DictCursor

    from backend.auth.external_identity.runtime_factory import (
        build_external_authenticator,
    )
    from backend.auth.external_identity.external_login_transaction import (
        issue_external_session,
        valid_external_authentication,
    )

    try:
        settings = get_settings()

        if settings.external_auth_enabled is not True:
            raise denied()

        engine = development_engine()

        authenticator = build_external_authenticator(
            settings=settings,
            engine=engine,
            connect=connect,
            dictionary_cursor=DictCursor,
        )

        if authenticator is None:
            raise denied()

        auth = authenticator.authenticate(
            body.username,
            body.password,
        )

        if not valid_external_authentication(auth):
            raise denied()

        with engine.execution_options(
            isolation_level="READ COMMITTED"
        ).begin() as conn:

            result = issue_external_session(conn, auth)

            if result is None:
                raise denied()

    except HTTPException:
        raise denied() from None

    except Exception:
        raise HTTPException(
            503,
            "Authentication temporarily unavailable",
            headers={"Cache-Control": "no-store"},
        ) from None

    response.headers["Cache-Control"] = "no-store"
    return result


def browser_result(result, response, remember, started, persistent):
    if remember:
        # Issuance has a fixed eight-hour ceiling; refresh uses exact expiry.
        set_remember_cookie(response, result["refresh_token"], started + timedelta(seconds=28800), persistent=persistent)
        return {**result, "refresh_token": "", "remembered": True}
    clear_remember_cookie(response)
    return result
