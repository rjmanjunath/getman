"""Offline historical reassignment fingerprint verification.

Reconstructs the original renewal request and checks its
canonical fingerprint against the grant and receipt.

This is a consistency check, not a cryptographic signature
or proof of trusted database provenance.
"""

from datetime import datetime
from hmac import compare_digest
from copy import deepcopy

from services.reassignment_renewal_replay_candidate import (
    fingerprint,
)

from services.task_historical_authority_binding_candidate import (
    verify_binding,
    valid_id,
    valid_fingerprint,
)

class HistoricalFingerprintDenied(ValueError):
    pass

def require(condition):
    if condition is not True:
        raise HistoricalFingerprintDenied(
            "Historical fingerprint rejected"
        )

def reconstruct_request(grant):
    require(type(grant) is dict)

    for field in (
        "task_id",
        "driver_worker_id",
        "authorized_by_user_id",
        "offer_generation",
    ):
        require(valid_id(grant.get(field)))

    expiry = grant.get("expires_at")

    require(type(expiry) is datetime)
    require(expiry.tzinfo is None)
    require(expiry.year >= 1000)

    # The original request contract has second precision.
    # Never silently truncate stored fractional seconds.
    require(expiry.microsecond == 0)

    return {
        "task_id": grant["task_id"],
        "driver_worker_id": grant["driver_worker_id"],
        "expected_generation": grant["offer_generation"] - 1,
        "request_id": grant.get("request_id"),
        "reason": grant.get("reason"),
        "expires_at": expiry.isoformat(timespec="seconds") + "Z",
    }

def recompute_fingerprint(grant):
    request = reconstruct_request(grant)

    result = fingerprint(
        grant["authorized_by_user_id"],
        request
    )

    require(valid_fingerprint(result))
    return result

def verify_historical_fingerprint(grant, evidence_records, now):
    require(type(grant) is dict)
    require(type(evidence_records) in (list, tuple))

    g = deepcopy(grant)
    rows = deepcopy(evidence_records)

    require(verify_binding(g, rows, now) is True)

    matches = [
        row for row in rows
        if row["authorization_id"] == g["id"]
    ]

    require(len(matches) == 1)

    receipt = matches[0]
    expected = recompute_fingerprint(g)

    require(valid_fingerprint(g.get("request_fingerprint")))
    require(valid_fingerprint(receipt.get("request_fingerprint")))

    require(compare_digest(expected, g["request_fingerprint"]))
    require(compare_digest(expected, receipt["request_fingerprint"]))

    return True
