"""Offline historical receipt validation. No provenance promotion."""

from copy import deepcopy
from hmac import compare_digest
from services.reassignment_authority_receipt_writer_candidate import (
    COLUMNS, VERIFICATION_FIELDS, validate_receipt,
)
from services.task_historical_authority_binding_candidate import (
    valid_id, valid_time, valid_reason, valid_fingerprint,
)
from services.task_historical_fingerprint_candidate import (
    recompute_fingerprint,
)

class HistoricalReceiptContractDenied(ValueError):
    pass

def require(condition):
    if condition is not True:
        raise HistoricalReceiptContractDenied("Receipt contract rejected")

OWNER_FIELD = "winning_vendor_owned_at_authorization"
RAW_COLUMNS = frozenset(COLUMNS) | {"evidence_id"}

def normalize_receipt(grant, raw, now):
    require(type(grant) is dict)
    require(type(raw) is dict)
    require(valid_time(now))
    g, row = deepcopy(grant), deepcopy(raw)
    require(set(row) == RAW_COLUMNS)
    require(valid_id(row["evidence_id"]))
    eid = row.pop("evidence_id")

    for field in VERIFICATION_FIELDS:
        require(type(row[field]) is int)
        require(row[field] == 1)
        row[field] = True

    owner = row[OWNER_FIELD]
    require(type(owner) is int)
    require(owner in (0, 1))
    row[OWNER_FIELD] = bool(owner)

    require(g.get("status") in (
        "ACTIVE", "CONSUMED", "REVOKED", "SUPERSEDED", "EXPIRED"
    ))
    require(valid_time(g.get("authorized_at")))
    require(g["authorized_at"] <= now)
    require(valid_reason(g.get("reason")))

    original = dict(g, status="ACTIVE",
                    closed_at=None, consumed_assignment_id=None)
    validated = validate_receipt(original, row)
    require(valid_fingerprint(g.get("request_fingerprint")))
    expected = recompute_fingerprint(g)
    require(compare_digest(expected, g["request_fingerprint"]))
    require(compare_digest(expected, validated["request_fingerprint"]))
    validated["evidence_id"] = eid
    require("source_verified" not in validated)
    require("authorization_committed" not in validated)
    return validated

def validate_receipt_set(task_id, grants, raw_rows, now):
    require(valid_id(task_id))
    require(valid_time(now))
    require(type(grants) in (list, tuple))
    require(type(raw_rows) in (list, tuple))
    require(len(grants) == len(raw_rows))
    grant_map, seen, matched, result = {}, set(), set(), []
    for g in grants:
        require(type(g) is dict)
        aid = g.get("id")
        require(valid_id(aid) and aid not in grant_map)
        require(valid_id(g.get("task_id")) and g["task_id"] == task_id)
        grant_map[aid] = g
    for row in raw_rows:
        require(type(row) is dict)
        eid, aid = row.get("evidence_id"), row.get("authorization_id")
        require(valid_id(eid) and eid not in seen)
        require(valid_id(aid) and aid not in matched and aid in grant_map)
        result.append(normalize_receipt(grant_map[aid], row, now))
        seen.add(eid)
        matched.add(aid)
    require(matched == set(grant_map))
    return tuple(sorted(result, key=lambda r: r["evidence_id"]))
