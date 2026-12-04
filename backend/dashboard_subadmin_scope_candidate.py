"""Unregistered monitoring-only policy; no permission code assumed."""
from sqlalchemy import text
from backend.integrations.data_logger.repository import validate_device_id

class ScopeDenied(PermissionError):
    pass

def role_of(principal):
    if getattr(getattr(principal, "account_status", None), "value", None) != "ACTIVE":
        raise ScopeDenied()
    role = getattr(getattr(principal, "role", None), "value", None)
    if role not in {"ADMIN", "SUPER_ADMIN", "SUBADMIN"}:
        raise ScopeDenied()
    if type(getattr(principal, "user_id", None)) is not int or principal.user_id < 1:
        raise ScopeDenied()
    return role

def resolve_scope(principal, engine, *, permission_code=None):
    if role_of(principal) in {"ADMIN", "SUPER_ADMIN"}:
        return None  # global monitoring only
    if not isinstance(permission_code, str) or not permission_code.strip():
        raise ScopeDenied()
    with engine.connect() as conn:
        if tuple(conn.execute(text("SELECT DATABASE(), CURRENT_USER(), @@server_uuid")).one()) != ("getman", "getman_app@127.0.0.1", "1cc77ef6-bbc9-11f1-8cc9-42010a800002"):
            raise ScopeDenied()
        rows = conn.execute(text("""SELECT DISTINCT d.external_device_id
          FROM device_access_grants g JOIN device_references d ON d.id=g.device_id
          JOIN users u ON u.id=g.user_id
          WHERE g.user_id=:uid AND u.status='ACTIVE' AND u.deleted_at IS NULL
          AND g.revoked_at IS NULL AND g.granted_at<=UTC_TIMESTAMP(6)
          AND (g.expires_at IS NULL OR g.expires_at>UTC_TIMESTAMP(6))
          AND g.access_scope='CURRENT_READING'
          AND EXISTS (SELECT 1 FROM device_access_grants s WHERE s.user_id=g.user_id AND s.device_id=g.device_id AND s.access_scope='DEVICE_SUMMARY' AND s.revoked_at IS NULL AND s.granted_at<=UTC_TIMESTAMP(6) AND (s.expires_at IS NULL OR s.expires_at>UTC_TIMESTAMP(6)))
          AND EXISTS (SELECT 1 FROM subadmin_permissions sp JOIN permissions p ON p.id=sp.permission_id WHERE sp.subadmin_user_id=g.user_id AND p.code=:code AND sp.revoked_at IS NULL AND sp.granted_at<=UTC_TIMESTAMP(6))
          ORDER BY d.external_device_id LIMIT 501"""), {"uid":principal.user_id,"code":permission_code}).scalars().all()
    if len(rows)>500: raise ScopeDenied()
    for device_id in rows: validate_device_id(device_id)
    return tuple(rows)

