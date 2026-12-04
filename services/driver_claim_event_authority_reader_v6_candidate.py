"""Offline task event and historical authority reader.

Requires a transaction-owned dictionary cursor.
Caller must hold the task serialization lock.
All event and authority evidence writers must obey
the same serialization protocol.

Read-only retrieval does not establish source trust.
Global lock integration remains pending.
"""
from copy import deepcopy
from datetime import datetime
import json
import re

class EventAuthorityReadDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise EventAuthorityReadDenied(
            "Invalid event or authority evidence"
        )

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def valid_time(value):
    return (
        type(value) is datetime
        and value.tzinfo is None
    )

def ascii_id(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 128
        and all(33 <= ord(c) <= 126 for c in value)
    )

def unique_json(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result

def invalid_constant(value):
    raise EventAuthorityReadDenied(
        "Invalid JSON constant"
    )

def normalize_details(value):
    if value is None:
        return None

    if type(value) in (str, bytes, bytearray):
        try:
            value = json.loads(
                value,
                object_pairs_hook=unique_json,
                parse_constant=invalid_constant,
            )
        except (ValueError, UnicodeError) as exc:
            raise EventAuthorityReadDenied(
                "Malformed event JSON"
            ) from exc

    require(type(value) is dict)
    return deepcopy(value)

class EventAuthorityReader:
    def __init__(self, cursor):
        self.cursor = cursor

    def rows(self, sql, params):
        self.cursor.execute(sql, params)
        rows = self.cursor.fetchall()

        require(type(rows) in (list, tuple))
        require(all(type(row) is dict for row in rows))

        return deepcopy(list(rows))

    def load_events(self, task_id):
        require(valid_id(task_id))

        rows = self.rows(
            "SELECT id, task_id, actor_user_id, "
            "event_type, previous_status, new_status, "
            "event_details, created_at "
            "FROM task_events WHERE task_id=%s "
            "ORDER BY id FOR UPDATE",
            (task_id,),
        )

        seen = set()

        for row in rows:
            require(valid_id(row.get("id")))
            require(row["id"] not in seen)
            seen.add(row["id"])

            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)

            require(type(row.get("event_type")) is str)
            require(bool(row["event_type"].strip()))
            require(valid_time(row.get("created_at")))
            require("event_details" in row)

            row["event_details"] = normalize_details(
                row["event_details"]
            )

            if row["event_type"] == (
                "DRIVER_ASSIGNMENT_CANCELLED"
            ):
                require(type(row["event_details"]) is dict)
                require(valid_id(row.get("actor_user_id")))

        return sorted(rows, key=lambda row: row["id"])

    def load_authority(self, task_id, grants):
        require(valid_id(task_id))
        require(type(grants) in (list, tuple))

        expected = {}

        for grant in grants:
            require(type(grant) is dict)
            require(valid_id(grant.get("id")))
            require(grant["id"] not in expected)
            require(valid_id(grant.get("task_id")))
            require(grant["task_id"] == task_id)
            expected[grant["id"]] = deepcopy(grant)

        rows = self.rows(
            "SELECT evidence_id, authorization_id, "
            "task_id, vendor_id, driver_worker_id, "
            "cancellation_id, offer_generation, "
            "actor_user_id, actor_role, actor_session_id, "
            "authorization_revision, operation, "
            "request_id, request_fingerprint, reason, "
            "authorized_at, expires_at, "
            "account_active_at_authorization, "
            "session_valid_at_authorization, "
            "revision_current_at_authorization, "
            "role_verified_at_authorization, "
            "winning_vendor_verified_at_authorization, "
            "resource_verified_at_authorization, "
            "winning_vendor_owned_at_authorization "
            "FROM task_reassignment_authority_evidence "
            "WHERE task_id=%s "
            "ORDER BY evidence_id FOR UPDATE",
            (task_id,),
        )

        seen = set()
        matched = set()

        for row in rows:
            eid = row.get("evidence_id")
            aid = row.get("authorization_id")

            require(valid_id(eid))
            require(eid not in seen)
            seen.add(eid)

            require(valid_id(aid))
            require(aid in expected)
            require(aid not in matched)
            matched.add(aid)

            grant = expected[aid]

            for field in (
                "task_id", "vendor_id",
                "driver_worker_id", "cancellation_id",
                "offer_generation",
            ):
                require(valid_id(row.get(field)))
                require(valid_id(grant.get(field)))
                require(row[field] == grant[field])

            require(valid_id(row.get("actor_user_id")))
            require(valid_id(
                grant.get("authorized_by_user_id")
            ))
            require(
                row["actor_user_id"]
                == grant["authorized_by_user_id"]
            )

            require(row.get("actor_role") in (
                "ADMIN", "VENDOR"
            ))
            require(
                row["actor_role"]
                == grant.get("authorized_by_role")
            )

            require(ascii_id(row.get("actor_session_id")))
            require(valid_id(
                row.get("authorization_revision")
            ))

            require(row.get("operation") ==
                    "GAS_TASK_AUTHORIZE_REASSIGNMENT")

            require(ascii_id(row.get("request_id")))

            fingerprint = row.get("request_fingerprint")

            require(type(fingerprint) is str)
            require(re.fullmatch(
                r"[0-9a-f]{64}", fingerprint
            ) is not None)

            require(type(row.get("reason")) is str)
            require(1 <= len(row["reason"]) <= 1000)
            require(bool(row["reason"].strip()))

            for field in (
                "authorized_at", "expires_at"
            ):
                require(valid_time(row.get(field)))
                require(valid_time(grant.get(field)))

            require(row["authorized_at"] < row["expires_at"])

            for field in (
                "request_id", "request_fingerprint",
                "reason", "authorized_at", "expires_at",
            ):
                require(field in grant)
                require(row[field] == grant[field])

            for field in (
                "account_active_at_authorization",
                "session_valid_at_authorization",
                "revision_current_at_authorization",
                "role_verified_at_authorization",
                "winning_vendor_verified_at_authorization",
                "resource_verified_at_authorization",
            ):
                require(type(row.get(field)) is int)
                require(row[field] == 1)
                row[field] = True

            owner = row.get(
                "winning_vendor_owned_at_authorization"
            )

            require(type(owner) is int)
            require(owner in (0, 1))

            if row["actor_role"] == "VENDOR":
                require(owner == 1)

            row[
                "winning_vendor_owned_at_authorization"
            ] = bool(owner)

        require(matched == set(expected))

        return sorted(
            rows, key=lambda row: row["evidence_id"]
        )
