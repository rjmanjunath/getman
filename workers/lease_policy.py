"""GETMAN J.2E-03A: pure notification lease policy; no database adapter."""
from dataclasses import dataclass, replace
from typing import Optional, Sequence

MAX_U64 = (1 << 64) - 1
UNRESOLVED = {"RUNNING", "OUTCOME_UNKNOWN"}
TERMINAL_SUCCESS = {"SUCCEEDED"}

class LeaseRejected(ValueError):
    pass

@dataclass(frozen=True)
class Delivery:
    delivery_id: int
    status: str
    fencing_version: int
    lease_expires_at: Optional[int]
    expires_at: int
    next_attempt_at: Optional[int]
    attempt_count: int
    max_attempts: int
    lease_token: Optional[bytes] = None

@dataclass(frozen=True)
class Attempt:
    status: str
    fencing_version: int

@dataclass(frozen=True)
class LeaseGrant:
    delivery: Delivery
    token: bytes
    fencing_version: int

def acquire_lease(
    delivery: Delivery,
    attempts: Sequence[Attempt],
    *,
    now: int,
    lease_seconds: int,
    token: bytes,
) -> LeaseGrant:
    """Calculate a lease transition; caller must persist it atomically."""
    if delivery.delivery_id <= 0:
        raise LeaseRejected("invalid delivery identity")
    if now < 0 or lease_seconds <= 0:
        raise LeaseRejected("invalid clock or lease duration")
    if not isinstance(token, bytes) or len(token) != 32:
        raise LeaseRejected("lease token must be exactly 32 bytes")
    if delivery.max_attempts <= 0 or delivery.attempt_count < 0:
        raise LeaseRejected("invalid attempt limits")
    if delivery.attempt_count > delivery.max_attempts:
        raise LeaseRejected("attempt count exceeds configured maximum")
    if now >= delivery.expires_at:
        raise LeaseRejected("delivery expired")
    if delivery.fencing_version < 0 or delivery.fencing_version >= MAX_U64:
        raise LeaseRejected("fencing version exhausted")

    if any(a.status in TERMINAL_SUCCESS for a in attempts):
        raise LeaseRejected("successful delivery attempt already exists")
    if any(a.status in UNRESOLVED for a in attempts):
        raise LeaseRejected("unresolved or unknown provider outcome")

    if delivery.status in {"PENDING", "RETRY_WAIT"}:
        if delivery.next_attempt_at is None or delivery.next_attempt_at > now:
            raise LeaseRejected("delivery is not due")
    elif delivery.status == "PROCESSING":
        if delivery.lease_expires_at is None or delivery.lease_expires_at > now:
            raise LeaseRejected("active lease cannot be stolen")
        # Reclaim is allowed only when no RUNNING/OUTCOME_UNKNOWN attempt exists.
    else:
        raise LeaseRejected("delivery status is not claimable")

    if delivery.attempt_count >= delivery.max_attempts:
        raise LeaseRejected("maximum attempt count reached")

    lease_until = min(now + lease_seconds, delivery.expires_at)
    if lease_until <= now:
        raise LeaseRejected("no usable lease interval")

    version = delivery.fencing_version + 1
    updated = replace(
        delivery,
        status="PROCESSING",
        fencing_version=version,
        lease_expires_at=lease_until,
        lease_token=token,
        # Attempt count is intentionally NOT incremented at lease acquisition.
        # It increments only when a protected provider attempt begins.
    )
    return LeaseGrant(updated, token, version)

def lease_is_current(
    delivery: Delivery, *, token: bytes, fencing_version: int, now: int
) -> bool:
    """Guard every worker completion against expiry and stale fencing."""
    return (
        delivery.status == "PROCESSING"
        and delivery.lease_token is not None
        and delivery.lease_token == token
        and delivery.fencing_version == fencing_version
        and delivery.lease_expires_at is not None
        and delivery.lease_expires_at > now
    )
