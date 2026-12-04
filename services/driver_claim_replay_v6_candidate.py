"""Offline committed claim replay policy."""
from types import MappingProxyType
from services.driver_claim_idempotency_v6_candidate import claim_fingerprint

class ReplayDenied(ValueError):
    pass

def require(condition):
    if condition is not True:
        raise ReplayDenied("Claim replay rejected")

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def resolve_replay(actor_user_id, payload, records, authority_verified):
    require(authority_verified is True)
    fingerprint = claim_fingerprint(actor_user_id, payload)
    require(type(records) in (list, tuple))
    require(len(records) <= 1)

    if not records:
        return MappingProxyType(dict(
            decision="NEW", fingerprint=fingerprint,
            assignment_id=None))

    row = records[0]
    require(type(row) is dict)
    require(valid_id(row.get("actor_user_id")))
    require(row["actor_user_id"] == actor_user_id)
    require(row.get("request_id") == payload["request_id"])
    require(row.get("operation") == "GAS_TASK_CLAIM")
    require(row.get("fingerprint") == fingerprint)
    require(row.get("status") == "COMMITTED")

    for key in ("task_id", "offer_id", "offer_generation"):
        require(type(row.get(key)) is int)
        require(row[key] == payload[key])

    require(valid_id(row.get("assignment_id")))

    return MappingProxyType(dict(
        decision="REPLAY", fingerprint=fingerprint,
        assignment_id=row["assignment_id"]))
