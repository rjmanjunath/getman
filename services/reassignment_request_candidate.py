
"""Offline reassignment request boundary.

Validates request shape only.
Does not establish actor authority, task eligibility,
historical provenance or transaction ownership.
"""

from datetime import datetime
from types import MappingProxyType
import re


class ReassignmentRequestDenied(ValueError):
    pass


FIELDS = (
    "task_id",
    "driver_worker_id",
    "expected_generation",
    "request_id",
    "reason",
    "expires_at",
)

UINT64_MAX = 2**64 - 1


def require(condition):
    if condition is not True:
        raise ReassignmentRequestDenied(
            "Invalid reassignment request"
        )


def valid_uint64(value, allow_zero=False):
    return (
        type(value) is int
        and (0 if allow_zero else 1) <= value <= UINT64_MAX
    )


def validate_request(payload):
    require(type(payload) is dict)
    require(set(payload) == set(FIELDS))

    require(valid_uint64(payload["task_id"]))
    require(valid_uint64(payload["driver_worker_id"]))

    generation = payload["expected_generation"]

    require(valid_uint64(generation, allow_zero=True))

    request_id = payload["request_id"]

    require(type(request_id) is str)
    require(1 <= len(request_id) <= 128)
    require(all(33 <= ord(c) <= 126 for c in request_id))

    reason = payload["reason"]

    require(type(reason) is str)
    require(1 <= len(reason) <= 1000)
    require(bool(reason.strip()))
    require(all(ord(c) >= 32 and ord(c) != 127 for c in reason))
    require(not any(0xD800 <= ord(c) <= 0xDFFF for c in reason))

    expires_at = payload["expires_at"]

    require(type(expires_at) is str)

    require(
        re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T"
            r"[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
            expires_at,
        ) is not None
    )

    try:
        expiry = datetime.fromisoformat(expires_at[:-1])
    except ValueError as exc:
        raise ReassignmentRequestDenied(
            "Invalid expiry timestamp"
        ) from exc

    require(expiry.tzinfo is None)
    require(expiry.year >= 1000)

    return MappingProxyType({
        "task_id": payload["task_id"],
        "driver_worker_id": payload["driver_worker_id"],
        "expected_generation": generation,
        "request_id": request_id,
        "reason": reason,
        "expires_at": expiry,
    })


def validate_renewal_time(request, now):
    require(type(now) is datetime)
    require(now.tzinfo is None)

    expiry = request["expires_at"]

    require(type(expiry) is datetime)
    require(expiry.tzinfo is None)
    require(expiry > now)

    require(request["expected_generation"] < UINT64_MAX)

    return True
