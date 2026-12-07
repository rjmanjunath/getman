from fastapi import HTTPException
from datetime import datetime, timezone
COOKIE = '__Host-getman-remember'
SESSION_COOKIE = '__Host-getman-session'
ORIGIN = 'https://getman.lifemedlink.com'
MAX_AGE = 28800

def allowed_browser_origin():
    from backend.config import get_settings

    environment = get_settings().app_env

    if environment == "development":
        from backend.database_local import require_local_environment

        require_local_environment()

        return "http://localhost:5173"

    if environment == "production":
        return ORIGIN

    raise RuntimeError("Unsupported browser environment")


def require_browser_origin(request):
    if request.headers.getlist('origin') != [allowed_browser_origin()] or request.headers.getlist('x-getman-session') != ['remember-v1']:
        raise HTTPException(403, 'Invalid session request', headers={'Cache-Control':'no-store'})

def persistence_preference(request):
    value = request.headers.getlist('x-getman-persist')
    if value not in (['0'], ['1']):
        raise HTTPException(403, 'Invalid session preference')
    return value == ['1']

def browser_cookie(request):
    a, b = request.cookies.get(COOKIE), request.cookies.get(SESSION_COOKIE)
    if a is not None and b is not None:
        raise HTTPException(409, 'Conflicting browser sessions')
    return (a, True) if a is not None else (b or '', False)

def set_remember_cookie(response, raw_token, expires_at, persistent=True):
    if not isinstance(raw_token, str) or not 1 <= len(raw_token) <= 512 or not raw_token.isascii() or any(not (c.isalnum() or c in '-_.~') for c in raw_token):
        raise ValueError('Invalid refresh token')
    if expires_at.tzinfo is None:
        raise ValueError('Timezone required')
    remaining = min(MAX_AGE, int((expires_at - datetime.now(timezone.utc)).total_seconds()))
    if remaining < 1:
        raise ValueError('Expired session')
    response.set_cookie(COOKIE if persistent else SESSION_COOKIE, raw_token, max_age=remaining if persistent else None, path='/', secure=True, httponly=True, samesite='strict')
    response.headers['Cache-Control'] = 'no-store'

def clear_remember_cookie(response):
    for name in (COOKIE, SESSION_COOKIE):
        response.delete_cookie(name, path='/', secure=True, httponly=True, samesite='strict')
    response.headers['Cache-Control'] = 'no-store'
