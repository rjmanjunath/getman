
"""Offline historical authority receipt SQL writer.

Caller must establish trusted authorization evidence,
hold the required locks and own the transaction.

This component does not authenticate evidence provenance.
It does not authorize reassignment or commit transactions.
"""

from datetime import datetime
from copy import deepcopy
import re


class AuthorityReceiptWriteDenied(RuntimeError):
    pass


def require(condition):
    if condition is not True:
        raise AuthorityReceiptWriteDenied(
            "Historical authority receipt rejected"
        )


def valid_id(value):
    return type(value) is int and 0 < value < 2**64


def ascii_id(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 128
        and all(33 <= ord(c) <= 126 for c in value)
    )


def valid_time(value):
    return (
        type(value) is datetime
        and value.tzinfo is None
    )


IDENTITY_FIELDS = (
    "authorization_id",
    "task_id",
    "vendor_id",
    "driver_worker_id",
    "cancellation_id",
    "offer_generation",
    "actor_user_id",
    "authorization_revision",
)

VERIFICATION_FIELDS = (
    "account_active_at_authorization",
    "session_valid_at_authorization",
    "revision_current_at_authorization",
    "role_verified_at_authorization",
    "winning_vendor_verified_at_authorization",
    "resource_verified_at_authorization",
)

COLUMNS = (
    "authorization_id",
    "task_id",
    "vendor_id",
    "driver_worker_id",
    "cancellation_id",
    "offer_generation",
    "actor_user_id",
    "actor_role",
    "actor_session_id",
    "authorization_revision",
    "operation",
    "request_id",
    "request_fingerprint",
    "reason",
    "authorized_at",
    "expires_at",
) + VERIFICATION_FIELDS + (
    "winning_vendor_owned_at_authorization",
)


def validate_receipt(grant, receipt):
    require(type(grant) is dict)
    require(type(receipt) is dict)

    g = deepcopy(grant)
    r = deepcopy(receipt)

    require(set(r) == set(COLUMNS))

    for field in IDENTITY_FIELDS:
        require(valid_id(r.get(field)))

    pairs = (
        ("id", "authorization_id"),
        ("task_id", "task_id"),
        ("vendor_id", "vendor_id"),
        ("driver_worker_id", "driver_worker_id"),
        ("cancellation_id", "cancellation_id"),
        ("offer_generation", "offer_generation"),
        ("authorized_by_user_id", "actor_user_id"),
    )

    for grant_field, receipt_field in pairs:
        require(valid_id(g.get(grant_field)))
        require(g[grant_field] == r[receipt_field])

    require(r["actor_role"] in ("ADMIN", "VENDOR"))
    require(g.get("authorized_by_role") == r["actor_role"])

    require(g.get("status") == "ACTIVE")
    require("closed_at" in g)
    require(g["closed_at"] is None)
    require("consumed_assignment_id" in g)
    require(g["consumed_assignment_id"] is None)

    require(ascii_id(r["actor_session_id"]))
    require(ascii_id(r["request_id"]))

    require(
        r["operation"]
        == "GAS_TASK_AUTHORIZE_REASSIGNMENT"
    )

    fingerprint = r["request_fingerprint"]

    require(type(fingerprint) is str)
    require(
        re.fullmatch(r"[0-9a-f]{64}", fingerprint)
        is not None
    )

    require(type(r["reason"]) is str)
    require(1 <= len(r["reason"]) <= 1000)
    require(bool(r["reason"].strip()))

    for field in ("authorized_at", "expires_at"):
        require(valid_time(r[field]))
        require(valid_time(g.get(field)))

    require(r["authorized_at"] < r["expires_at"])

    for field in (
        "request_id",
        "request_fingerprint",
        "reason",
        "authorized_at",
        "expires_at",
    ):
        require(field in g)
        require(g[field] == r[field])

    for field in VERIFICATION_FIELDS:
        require(r[field] is True)

    owner = r["winning_vendor_owned_at_authorization"]

    require(type(owner) is bool)

    if r["actor_role"] == "VENDOR":
        require(owner is True)

    return r


class AuthorityReceiptWriter:
    def __init__(self, cursor):
        self.cursor = cursor

    def insert(self, grant, receipt):
        r = validate_receipt(grant, receipt)

        params = tuple(
            int(r[field])
            if type(r[field]) is bool
            else r[field]
            for field in COLUMNS
        )

        sql = (
            "INSERT INTO task_reassignment_authority_evidence ("
            + ", ".join(COLUMNS)
            + ") VALUES ("
            + ", ".join(["%s"] * len(COLUMNS))
            + ")"
        )

        self.cursor.execute(sql, params)

        require(type(self.cursor.rowcount) is int)
        require(self.cursor.rowcount == 1)

        evidence_id = self.cursor.lastrowid
        require(valid_id(evidence_id))

        return evidence_id
