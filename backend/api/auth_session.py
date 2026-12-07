from datetime import datetime, timezone
from functools import lru_cache
from fastapi import APIRouter, Depends, HTTPException, Response, Request
from backend.auth.remember_cookie import browser_cookie, require_browser_origin, set_remember_cookie, clear_remember_cookie
from pydantic import BaseModel, ConfigDict, Field
from backend.auth.auth_config import signing_key, auth_config
from backend.api.auth_identity import current_principal
from backend.auth.jwt_candidate import issue_access_token
from backend.auth.session_repository_candidate import AuthenticationRepository
from backend.database import create_session_factory
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse


class SafeSessionRoute(APIRoute):
    """Protect authentication request values."""

    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def safe_handler(request):
            try:
                response = await original_handler(request)
            except RequestValidationError:
                return JSONResponse(
                    status_code=422,
                    content={
                        "detail": "Invalid authentication request"
                    },
                    headers={
                        "Cache-Control": "no-store"
                    },
                )

            response.headers["Cache-Control"] = "no-store"
            return response

        return safe_handler


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
    route_class=SafeSessionRoute,
)

class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, hide_input_in_errors=True)
    refresh_token: str = Field(min_length=0, max_length=512, repr=False)

@lru_cache(maxsize=1)
def repository():
    from backend.auth.local_authentication_engine_v2 import authentication_engine as development_engine
    engine = development_engine().execution_options(isolation_level='READ COMMITTED')
    return AuthenticationRepository(create_session_factory(engine))

@router.post('/refresh')
def refresh(body: RefreshRequest, response: Response, request: Request):
    remembered = request.headers.get("x-getman-session") is not None
    if remembered:
        require_browser_origin(request)
        if body.refresh_token:
            raise HTTPException(422, "Invalid session request")
        raw, persistent = browser_cookie(request)
    else:
        if browser_cookie(request)[0]:
            raise HTTPException(403, "Invalid session request")
        raw = body.refresh_token
        if not raw:
            raise HTTPException(422, "Invalid session request")
    key = signing_key()
    result = repository().rotate_refresh_token(raw, now=datetime.now(timezone.utc), lifetime_seconds=28800)
    if result is None or result.status != 'ROTATED':
        if remembered:
            denied = JSONResponse(status_code=401, content={'detail':'Invalid refresh token'})
            clear_remember_cookie(denied)
            return denied
        raise HTTPException(401, 'Invalid refresh token', headers={'Cache-Control': 'no-store'})
    session = result.session
    remaining = int((session.expires_at - datetime.now(timezone.utc)).total_seconds())
    lifetime = min(900, remaining)
    if lifetime < 1:
        raise HTTPException(401, 'Session expired', headers={'Cache-Control': 'no-store'})
    access = issue_access_token(private_key=key, key_id=auth_config().key_id, issuer=auth_config().issuer, audience=auth_config().audience, subject=str(session.user_id), session_id=session.session_id, authorization_revision=session.authorization_revision, lifetime_seconds=lifetime)
    response.headers['Cache-Control'] = 'no-store'
    if remembered:
        set_remember_cookie(response, result.raw_token, session.expires_at, persistent=persistent)
        return dict(access_token=access, refresh_token="", token_type="bearer", expires_in=lifetime, remembered=True)
    return dict(access_token=access, refresh_token=result.raw_token, token_type='bearer', expires_in=lifetime)

@router.post('/logout')
def logout(response: Response, request: Request, principal=Depends(current_principal)):
    if browser_cookie(request)[0] or request.headers.get("x-getman-session") is not None:
        require_browser_origin(request)
    result = repository().revoke_session(principal.session.session_id, authenticated_user_id=principal.user_id, now=datetime.now(timezone.utc))
    if result is not True:
        raise HTTPException(401, 'Invalid session', headers={'Cache-Control': 'no-store'})
    response.headers['Cache-Control'] = 'no-store'
    clear_remember_cookie(response)
    return {'status': 'logged_out'}
