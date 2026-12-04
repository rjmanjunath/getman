
"""Offline historical reassignment authority verifier.

Evidence must come from independently verified,
durable authorization-time records.

Current roles alone cannot establish historical
authority. This module does not authenticate the
evidence source or query a database.
"""

from datetime import datetime
from copy import deepcopy


class HistoricalAuthorityDenied(ValueError):
    pass


def require(condition):
    if condition is not True:
        raise HistoricalAuthorityDenied(
            "Historical reassignment authority rejected"
        )


def valid_id(value):
    return (
        type(value) is int
        and 1 <= value <= (1 << 64) - 1
    )


def valid_time(value):
    return (
        type(value) is datetime
        and value.tzinfo is None
    )


def verify_historical_authority(
    grant, evidence_records, now
):
    require(type(grant) is dict)
    require(type(evidence_records) in (list, tuple))
    require(valid_time(now))

    pairs = (
        ("id", "authorization_id"),
        ("task_id", "task_id"),
        ("vendor_id", "vendor_id"),
        ("driver_worker_id", "driver_worker_id"),
        ("cancellation_id", "cancellation_id"),
        ("authorized_by_user_id", "actor_user_id"),
        ("offer_generation", "offer_generation"),
    )

    for grant_key, evidence_key in pairs:
        require(valid_id(grant.get(grant_key)))

    role = grant.get("authorized_by_role")

    require(type(role) is str)
    require(role in ("ADMIN", "VENDOR"))

    authorized_at = grant.get("authorized_at")

    require(valid_time(authorized_at))
    require(authorized_at <= now)

    seen = set()
    matches = []

    for row in evidence_records:
        require(type(row) is dict)

        evidence_id = row.get("evidence_id")

        require(valid_id(evidence_id))
        require(evidence_id not in seen)

        seen.add(evidence_id)

        require(valid_id(row.get("authorization_id")))

        if row["authorization_id"] == grant["id"]:
            matches.append(row)

    require(len(matches) == 1)

    evidence = matches[0]

    for grant_key, evidence_key in pairs:
        require(valid_id(evidence.get(evidence_key)))
        require(evidence[evidence_key] == grant[grant_key])

    require(evidence.get("actor_role") == role)

    require(valid_time(evidence.get("authorized_at")))
    require(evidence["authorized_at"] == authorized_at)

    require(
        evidence.get("operation")
        == "GAS_TASK_AUTHORIZE_REASSIGNMENT"
    )

    for field in (
        "source_verified",
        "account_active_at_authorization",
        "session_valid_at_authorization",
        "revision_current_at_authorization",
        "role_verified_at_authorization",
        "winning_vendor_verified_at_authorization",
        "resource_verified_at_authorization",
        "authorization_committed",
    ):
        require(evidence.get(field) is True)

    if role == "VENDOR":
        require(
            evidence.get(
                "winning_vendor_owned_at_authorization"
            ) is True
        )

    return True


def build_historical_authority_verifier(
    evidence_records, now
):
    require(type(evidence_records) in (list, tuple))
    require(valid_time(now))

    snapshot = deepcopy(evidence_records)

    def verify(grant):
        return verify_historical_authority(
            grant, snapshot, now
        )

    return verify
