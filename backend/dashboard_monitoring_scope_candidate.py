"""Option A: global monitoring only, with authenticated principal supplied by caller."""
from fastapi import HTTPException

def require_monitoring(principal):
    if principal.account_status.value != "ACTIVE" or principal.role.value not in {"ADMIN", "SUPER_ADMIN"}:
        raise HTTPException(403, "Monitoring access denied")
    return principal

