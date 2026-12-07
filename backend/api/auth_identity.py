from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import text
from backend.auth.session_binding import parse_session_binding
from backend.auth.session_source_runtime import authorize_bound_session
from backend.auth.auth_config import signing_key, auth_config
from backend.auth.trusted_principal_candidate import TrustedIdentityRecord, authenticate_access_token
from backend.auth.session_lifecycle_candidate import SessionRecord, session_is_active
from services.authorization_models_candidate import AccountStatus, Role
router = APIRouter(prefix='/api/auth', tags=['Authentication'])
bearer = HTTPBearer(auto_error=False)

def utc(value):
    return None if value is None else value.replace(tzinfo=timezone.utc)

def identity_lookup(*, user_id, session_id):
    from backend.auth.local_authentication_engine_v2 import authentication_engine as development_engine
    with development_engine().connect() as conn:
        row = conn.execute(text('\n            SELECT u.id,u.status,r.authorization_revision AS current_revision,\n                   s.session_id,s.user_id,s.issued_at,s.expires_at,\n                   s.last_activity_at,s.authorization_revision,s.revoked_at,s.identity_source,s.external_user_id,s.external_role\n            FROM users u\n            JOIN auth_user_revisions r ON r.user_id=u.id\n            JOIN auth_sessions s ON s.user_id=u.id\n            WHERE u.id=:uid AND s.session_id=:sid\n        '), dict(uid=user_id, sid=session_id)).mappings().one_or_none()
        if row is None:
            return None
        roles = conn.execute(text('\n            SELECT r.code FROM user_roles ur\n            JOIN roles r ON r.id=ur.role_id\n            WHERE ur.user_id=:uid\n        '), dict(uid=user_id)).scalars().all()
        binding = parse_session_binding(
            row['identity_source'],
            row['external_user_id'],
            row['external_role'],
        )
        if binding is None:
            return None

        if row['id'] != user_id or row['user_id'] != user_id:
            return None

        if row['session_id'] != session_id:
            return None

        if row['authorization_revision'] != row['current_revision']:
            return None

        if row['revoked_at'] is not None:
            return None

        try:
            session = SessionRecord(session_id=row['session_id'], user_id=row['user_id'], issued_at=utc(row['issued_at']), expires_at=utc(row['expires_at']), last_activity_at=utc(row['last_activity_at']), authorization_revision=row['authorization_revision'], revoked_at=utc(row['revoked_at']))
        except (ValueError, TypeError):
            return None
        if not session_is_active(
            session, datetime.now(timezone.utc),
            row['current_revision'],
        ):
            return None
        if row['status'] != 'ACTIVE':
            return None
        if not authorize_bound_session(
            conn,
            binding=binding,
            user_id=user_id,
            account_status=row['status'],
            roles=tuple(roles),
            revision=row['current_revision'],
        ):
            return None
        try:
            return TrustedIdentityRecord(user_id=row['id'], account_status=AccountStatus(row['status']), roles=tuple((Role(r) for r in roles)), session=session, current_revision=row['current_revision'])
        except (ValueError, TypeError):
            return None

def current_principal(credentials: HTTPAuthorizationCredentials=Depends(bearer)):
    if credentials is None:
        raise HTTPException(401, 'Authentication required', headers={'WWW-Authenticate': 'Bearer'})
    principal = authenticate_access_token(credentials.credentials, public_keys={auth_config().key_id: signing_key().public_key()}, issuer=auth_config().issuer, audience=auth_config().audience, identity_lookup=identity_lookup)
    if principal is None:
        raise HTTPException(401, 'Invalid or expired session', headers={'WWW-Authenticate': 'Bearer'})
    return principal

@router.get('/me')
def me(response: Response, principal=Depends(current_principal)):
    response.headers['Cache-Control'] = 'no-store'
    return dict(user_id=principal.user_id, role=principal.role.value, status=principal.account_status.value)
