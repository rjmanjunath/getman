from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import text
from backend.auth.auth_user_lock import acquire_user_lock


from backend.auth.session_binding import parse_session_binding
from backend.auth.session_source_runtime import authorize_bound_session

def require_locked_admin(conn, principal):
    uid = principal.user_id
    acquire_user_lock(conn, uid)
    args = {"uid":uid, "sid":principal.session.session_id}
    revision = conn.execute(text(
        "SELECT authorization_revision FROM auth_user_revisions "
        "WHERE user_id=:uid"),args).scalar_one_or_none()
    account = conn.execute(text(
        "SELECT status FROM users WHERE id=:uid"
        ),args).scalar_one_or_none()
    roles = conn.execute(text(
        "SELECT r.code FROM user_roles ur JOIN roles r "
        "ON r.id=ur.role_id WHERE ur.user_id=:uid"),args).scalars().all()
    session = conn.execute(text(
        "SELECT * FROM auth_sessions WHERE session_id=:sid "
        "AND user_id=:uid FOR UPDATE"),args).mappings().first()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if (principal.role.value != "ADMIN" or account != "ACTIVE"
        or tuple(roles) != ("ADMIN",) or session is None
        or revision is None or session["revoked_at"] is not None
        or revision != principal.session.authorization_revision
        or revision != session["authorization_revision"]
        or not session["issued_at"] <= session["last_activity_at"]
            <= now < session["expires_at"]):
        raise HTTPException(403,"Administrator authorization denied")

    try:
        binding = parse_session_binding(
            session["identity_source"],
            session["external_user_id"],
            session["external_role"],
        )

        authorized = (
            binding is not None
            and authorize_bound_session(
                conn,
                binding=binding,
                user_id=uid,
                account_status=account,
                roles=tuple(roles),
                revision=revision,
            ) is True
        )

    except Exception:
        authorized = False

    if not authorized:
        raise HTTPException(
            403,
            "Administrator authorization denied",
        )

    return uid
