"""Offline composition decision kernel; NOT a trusted evidence builder or API gate.
Only DEVICE_READ is enabled pending resource-specific adapters for other operations.
All evidence must be derived server-side in the eventual transaction adapter.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Evidence:
    role: str
    operation: str
    resource_kind: str
    source: str
    fields: tuple
    supported_fields: frozenset
    account_active: bool
    session_valid: bool
    revision_current: bool
    resource_verified: bool
    permission_granted: bool
    device_granted: bool
    fields_granted: bool
    vendor_owned: bool
    assigned_gas: bool
    assigned_service: bool
    operational_eligible: bool
    fields_safe: bool


def authorize(e):
    if type(e) is not Evidence:
        return False
    for name in ("role", "operation", "resource_kind", "source"):
        if type(getattr(e, name)) is not str:
            return False
    for name in ("account_active", "session_valid", "revision_current",
                 "resource_verified", "permission_granted", "device_granted",
                 "fields_granted", "vendor_owned", "assigned_gas",
                 "assigned_service", "operational_eligible", "fields_safe"):
        if type(getattr(e, name)) is not bool:
            return False
    if e.role not in ("ADMIN", "SUBADMIN", "VENDOR", "DRIVER", "TECHNICIAN"):
        return False
    if e.operation != "DEVICE_READ" or e.resource_kind != "DEVICE":
        return False
    if e.source not in ("GETMAN", "DATA_LOGGER"):
        return False
    if type(e.fields) is not tuple or not e.fields or type(e.supported_fields) is not frozenset:
        return False
    if any(type(f) is not str or not f or f.strip() != f for f in (*e.fields, *e.supported_fields)):
        return False
    if len(set(e.fields)) != len(e.fields) or not set(e.fields) <= e.supported_fields:
        return False
    if not all((e.account_active, e.session_valid, e.revision_current,
                e.resource_verified, e.fields_safe)):
        return False
    if e.role == "ADMIN":
        return True
    if not all((e.permission_granted, e.device_granted, e.fields_granted,
                e.operational_eligible)):
        return False
    return {"SUBADMIN": True, "VENDOR": e.vendor_owned,
            "DRIVER": e.assigned_gas, "TECHNICIAN": e.assigned_service}[e.role]
