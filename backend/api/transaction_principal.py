from fastapi import Depends,HTTPException
from backend.api.auth_identity import current_principal,bearer
from backend.auth.auth_config import signing_key, auth_config
from backend.auth.jwt_candidate import verify_access_token

def bind_transaction_principal(principal,claims):
    if (type(claims) is not dict
        or claims.get("sub")!=str(principal.user_id)
        or claims.get("sid")!=principal.session.session_id
        or claims.get("authz_rev")!=principal.session.authorization_revision
        or type(claims.get("exp")) is not int):
        raise HTTPException(401,"Invalid transaction authority")
    return dict(
        user_id=principal.user_id,
        role=principal.role.value,
        session_id=principal.session.session_id,
        revision=principal.session.authorization_revision,
        expires_at=claims["exp"])

def transaction_principal(
    principal=Depends(current_principal),
    credentials=Depends(bearer)):
    if credentials is None:
        raise HTTPException(401,"Authentication required")
    config=auth_config()
    claims=verify_access_token(
        credentials.credentials,
        public_keys={config.key_id:signing_key().public_key()},
        issuer=config.issuer,audience=config.audience)
    return bind_transaction_principal(principal,claims)
