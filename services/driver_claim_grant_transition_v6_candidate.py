"""Offline authorization transition for a verified claim."""
from datetime import datetime
from types import MappingProxyType

class GrantTransitionDenied(ValueError):
    pass

def require(condition):
    if condition is not True:
        raise GrantTransitionDenied("Invalid grant transition")

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def valid_time(value):
    return type(value) is datetime and value.tzinfo is None

def resolve_grant(decision, grant, now):
    require(type(decision) in (dict, MappingProxyType))
    require(decision.get("claim_authorized") is True)
    require(decision.get("operation") == "GAS_TASK_CLAIM")
    require(valid_time(now))

    for key in ("task_id", "vendor_id", "driver_worker_id"):
        require(valid_id(decision.get(key)))

    generation = decision.get("offer_generation")
    require(type(generation) is int and 0 <= generation < 2**64)

    personal = decision.get("personal_authorization_required")
    require(type(personal) is bool)

    auth_id = decision.get("authorization_id")

    if generation == 0:
        require(grant is None)
        require(personal is False and auth_id is None)
        return ("NONE", None)

    require(type(grant) is dict)

    for key in ("id", "task_id", "vendor_id", "driver_worker_id"):
        require(valid_id(grant.get(key)))

    for key in ("task_id", "vendor_id", "offer_generation"):
        require(type(grant.get(key)) is int)
        require(grant[key] == decision[key])

    require(valid_time(grant.get("authorized_at")))
    require(valid_time(grant.get("expires_at")))
    require(grant["authorized_at"] <= now)
    require(grant["authorized_at"] < grant["expires_at"])

    same_driver = grant["driver_worker_id"] == decision["driver_worker_id"]
    status = grant.get("status")

    if personal:
        require(same_driver)
        require(valid_id(auth_id) and auth_id == grant["id"])
        require(status == "ACTIVE")
        require(grant.get("closed_at") is None)
        require(now < grant["expires_at"])
        return ("CONSUMED", grant["id"])

    require(auth_id is None)
    require(not same_driver)

    if status == "EXPIRED":
        closed = grant.get("closed_at")
        require(valid_time(closed))
        require(grant["expires_at"] <= closed <= now)
        return ("PRESERVE", grant["id"])

    require(status == "ACTIVE")
    require(grant.get("closed_at") is None)

    if now >= grant["expires_at"]:
        return ("EXPIRED", grant["id"])

    return ("SUPERSEDED", grant["id"])
