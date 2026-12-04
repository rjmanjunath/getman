"""Offline historical request binding candidate.

This module checks record consistency only.
It does not establish database provenance, authenticate
historical sessions, or prove transaction commitment.
No database connections or SQL execution.
"""

import re
from datetime import datetime

from services.task_historical_authority_candidate import (
    verify_historical_authority,
)

class HistoricalBindingDenied(ValueError):
    pass

def require(condition):
    if condition is not True:
        raise HistoricalBindingDenied(
            "Historical request binding rejected"
        )

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def valid_time(value):
    return (
        type(value) is datetime
        and value.tzinfo is None
        and value.year >= 1000
    )

def valid_request(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 128
        and all(33 <= ord(c) <= 126 for c in value)
    )

def valid_reason(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 1000
        and bool(value.strip())
        and all(
            ord(c) >= 32
            and ord(c) != 127
            and not 0xD800 <= ord(c) <= 0xDFFF
            for c in value
        )
    )

def valid_fingerprint(value):
    return (
        type(value) is str
        and re.fullmatch("[0-9a-f]{64}", value) is not None
    )

def verify_binding(grant, evidence_records, now):
    require(type(grant) is dict)
    require(type(evidence_records) in (list, tuple))
    require(valid_time(now))

    require(valid_id(grant.get("id")))
    require(valid_request(grant.get("request_id")))
    require(valid_fingerprint(grant.get("request_fingerprint")))
    require(valid_reason(grant.get("reason")))
    require(valid_time(grant.get("authorized_at")))
    require(valid_time(grant.get("expires_at")))

    require(
        grant["authorized_at"] <= now
        and grant["authorized_at"] < grant["expires_at"]
    )

    seen_evidence = set()
    seen_authorizations = set()
    matches = []

    for row in evidence_records:
        require(type(row) is dict)

        eid = row.get("evidence_id")
        aid = row.get("authorization_id")

        require(valid_id(eid))
        require(valid_id(aid))
        require(eid not in seen_evidence)
        require(aid not in seen_authorizations)

        seen_evidence.add(eid)
        seen_authorizations.add(aid)

        if aid == grant["id"]:
            matches.append(row)

    require(len(matches) == 1)
    evidence = matches[0]

    require(valid_request(evidence.get("request_id")))
    require(valid_fingerprint(evidence.get("request_fingerprint")))
    require(valid_reason(evidence.get("reason")))
    require(valid_time(evidence.get("expires_at")))

    for field in (
        "request_id",
        "request_fingerprint",
        "reason",
        "authorized_at",
        "expires_at",
    ):
        require(field in evidence)
        require(evidence[field] == grant[field])

    require(valid_request(evidence.get("actor_session_id")))
    require(valid_id(evidence.get("authorization_revision")))

    # Existing verifier still requires trusted provenance.
    # Never create or promote those flags here.
    require(
        verify_historical_authority(
            grant, evidence_records, now
        ) is True
    )

    return True
