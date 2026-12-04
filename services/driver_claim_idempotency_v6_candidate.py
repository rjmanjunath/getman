"""Offline claim idempotency fingerprint candidate."""
from hashlib import sha256
import json
from services.driver_claim_request_v6_candidate import validate_claim_request

class IdempotencyDenied(ValueError):
    pass

def claim_fingerprint(actor_user_id, payload):
    if type(actor_user_id) is not int or not 0 < actor_user_id < 2**64:
        raise IdempotencyDenied("Invalid authenticated actor")

    request = validate_claim_request(payload)

    canonical = [
        "GETMAN:GAS_TASK_CLAIM:V6",
        actor_user_id,
        request["task_id"],
        request["offer_id"],
        request["offer_generation"],
        request["request_id"],
    ]

    encoded = json.dumps(
        canonical, ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")

    return sha256(encoded).hexdigest()
