
"""Offline Driver Claim V6 request contract.

No database access.
No application integration.
Request validation does not grant authorization.
"""

from types import MappingProxyType

MAX_UINT64 = (1 << 64) - 1

REQUIRED_FIELDS = frozenset({
    "task_id",
    "offer_id",
    "offer_generation",
    "request_id",
})


class ClaimRequestDenied(ValueError):
    pass


def require(condition):
    if condition is not True:
        raise ClaimRequestDenied(
            "Invalid driver claim request"
        )


def valid_number(value, allow_zero=False):
    return (
        type(value) is int
        and (0 if allow_zero else 1)
        <= value <= MAX_UINT64
    )


def valid_request_id(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 128
        and all(33 <= ord(c) <= 126 for c in value)
    )


def validate_claim_request(payload):
    require(type(payload) is dict)
    require(set(payload) == REQUIRED_FIELDS)

    require(valid_number(payload["task_id"]))
    require(valid_number(payload["offer_id"]))

    require(valid_number(
        payload["offer_generation"],
        allow_zero=True,
    ))

    require(valid_request_id(payload["request_id"]))

    return MappingProxyType(dict(payload))
