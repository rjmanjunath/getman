"""Offline claim write sequence. No database operations."""
from types import MappingProxyType

class WritePlanDenied(ValueError):
    pass

STEPS = (
    "INSERT_ASSIGNMENT",
    "ACCEPT_SELECTED_OFFER",
    "REVOKE_COMPETING_OFFERS",
    "RESOLVE_REASSIGNMENT_AUTHORIZATION",
    "CLOSE_OFFER_GENERATION",
    "MARK_DRIVER_BUSY",
    "MARK_TASK_ASSIGNED",
    "INSERT_TASK_EVENT",
    "INSERT_CLAIM_RECEIPT",
)

def require(condition):
    if condition is not True:
        raise WritePlanDenied("Invalid claim write plan")

def build_write_plan(decision, replay):
    require(type(decision) in (dict, MappingProxyType))
    require(type(replay) in (dict, MappingProxyType))
    require(decision.get("claim_authorized") is True)
    require(decision.get("operation") == "GAS_TASK_CLAIM")
    require(replay.get("decision") == "NEW")
    require(replay.get("assignment_id") is None)

    for key in ("actor_user_id", "driver_worker_id",
                "vendor_id", "task_id", "offer_id"):
        value = decision.get(key)
        require(type(value) is int and 0 < value < 2**64)

    generation = decision.get("offer_generation")
    require(type(generation) is int and 0 <= generation < 2**64)

    from services.driver_claim_idempotency_v6_candidate import claim_fingerprint

    payload = {
        key: decision[key]
        for key in ("task_id", "offer_id",
                    "offer_generation", "request_id")
    }

    fingerprint = claim_fingerprint(
        decision["actor_user_id"], payload)

    require(replay.get("fingerprint") == fingerprint)

    personal = decision.get("personal_authorization_required")
    require(type(personal) is bool)

    authorization = decision.get("authorization_id")

    if personal:
        require(type(authorization) is int)
        require(0 < authorization < 2**64)
        require(generation > 0)
    else:
        require(authorization is None)

    return MappingProxyType(dict(
        decision=MappingProxyType({
            key: decision[key]
            for key in (
                "operation", "claim_authorized",
                "actor_user_id", "driver_worker_id",
                "vendor_id", "task_id", "offer_id",
                "offer_generation", "request_id",
                "authorization_id",
                "personal_authorization_required",
            )
        }),
        fingerprint=fingerprint,
        steps=STEPS,
    ))
