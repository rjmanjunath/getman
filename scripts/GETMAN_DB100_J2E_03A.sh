#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

ROOT="$HOME"
PREP="$ROOT/getman-db100-notification-preparation.JGX7BQmc/preparation.py"

if [[ ! -f "$PREP" || -L "$PREP" ]]; then
  echo "HOLD: Expected preparation candidate missing or unsafe"
  exit 1
fi

OUT="$(mktemp -d "$ROOT/getman-db100-notification-lease-policy.XXXXXXXX")"
chmod 700 "$OUT"
cp -- "$PREP" "$OUT/preparation.py"
chmod 600 "$OUT/preparation.py"

cat > "$OUT/lease_policy.py" <<'PY'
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
PY

cat > "$OUT/test_lease_policy.py" <<'PY'
import unittest
from lease_policy import (
    Attempt, Delivery, LeaseRejected, acquire_lease, lease_is_current
)

TOKEN = b"T" * 32

def pending(**kw):
    values = dict(
        delivery_id=7, status="PENDING", fencing_version=0,
        lease_expires_at=None, expires_at=1000, next_attempt_at=10,
        attempt_count=0, max_attempts=3, lease_token=None,
    )
    values.update(kw)
    return Delivery(**values)

class Tests(unittest.TestCase):
    def test_pending_acquires(self):
        g = acquire_lease(pending(), [], now=20, lease_seconds=60, token=TOKEN)
        self.assertEqual(g.delivery.status, "PROCESSING")
        self.assertEqual(g.fencing_version, 1)

    def test_attempt_count_not_incremented(self):
        d = pending(attempt_count=1)
        g = acquire_lease(d, [Attempt("FAILED", 1)], now=20,
                          lease_seconds=60, token=TOKEN)
        self.assertEqual(g.delivery.attempt_count, 1)

    def test_retry_wait_due(self):
        d = pending(status="RETRY_WAIT", next_attempt_at=20)
        self.assertEqual(acquire_lease(d, [], now=20, lease_seconds=10,
                                      token=TOKEN).delivery.status, "PROCESSING")

    def test_not_yet_due(self):
        with self.assertRaises(LeaseRejected):
            acquire_lease(pending(next_attempt_at=21), [], now=20,
                          lease_seconds=10, token=TOKEN)

    def test_active_lease_not_stolen(self):
        d = pending(status="PROCESSING", lease_expires_at=30, lease_token=b"A"*32)
        with self.assertRaises(LeaseRejected):
            acquire_lease(d, [], now=20, lease_seconds=10, token=TOKEN)

    def test_expired_lease_reclaimed_and_fenced(self):
        d = pending(status="PROCESSING", lease_expires_at=20,
                    lease_token=b"A"*32, fencing_version=4)
        g = acquire_lease(d, [Attempt("FAILED", 4)], now=20,
                          lease_seconds=30, token=TOKEN)
        self.assertEqual(g.fencing_version, 5)

    def test_unresolved_attempt_blocks_reclaim(self):
        d = pending(status="PROCESSING", lease_expires_at=20)
        with self.assertRaises(LeaseRejected):
            acquire_lease(d, [Attempt("RUNNING", 1)], now=20,
                          lease_seconds=30, token=TOKEN)

    def test_unknown_outcome_blocks_reclaim(self):
        d = pending(status="PROCESSING", lease_expires_at=20)
        with self.assertRaises(LeaseRejected):
            acquire_lease(d, [Attempt("OUTCOME_UNKNOWN", 1)], now=20,
                          lease_seconds=30, token=TOKEN)

    def test_success_blocks_reclaim(self):
        d = pending(status="PROCESSING", lease_expires_at=20)
        with self.assertRaises(LeaseRejected):
            acquire_lease(d, [Attempt("SUCCEEDED", 1)], now=20,
                          lease_seconds=30, token=TOKEN)

    def test_delivery_expiry(self):
        with self.assertRaises(LeaseRejected):
            acquire_lease(pending(expires_at=20), [], now=20,
                          lease_seconds=10, token=TOKEN)

    def test_max_attempts(self):
        with self.assertRaises(LeaseRejected):
            acquire_lease(pending(attempt_count=3), [], now=20,
                          lease_seconds=10, token=TOKEN)

    def test_bad_token(self):
        with self.assertRaises(LeaseRejected):
            acquire_lease(pending(), [], now=20, lease_seconds=10, token=b"short")

    def test_fencing_overflow(self):
        with self.assertRaises(LeaseRejected):
            acquire_lease(pending(fencing_version=(1<<64)-1), [], now=20,
                          lease_seconds=10, token=TOKEN)

    def test_stale_worker_rejected(self):
        d = pending(status="PROCESSING", fencing_version=9,
                    lease_expires_at=80, lease_token=TOKEN)
        self.assertFalse(lease_is_current(
            d, token=TOKEN, fencing_version=8, now=30
        ))

    def test_expired_worker_rejected(self):
        d = pending(status="PROCESSING", fencing_version=9,
                    lease_expires_at=30, lease_token=TOKEN)
        self.assertFalse(lease_is_current(
            d, token=TOKEN, fencing_version=9, now=30
        ))

    def test_current_worker_accepted(self):
        d = pending(status="PROCESSING", fencing_version=9,
                    lease_expires_at=40, lease_token=TOKEN)
        self.assertTrue(lease_is_current(
            d, token=TOKEN, fencing_version=9, now=30
        ))

if __name__ == "__main__":
    unittest.main(verbosity=2)
PY

python3 - "$OUT" <<'PY'
import ast, hashlib, pathlib, sys
root = pathlib.Path(sys.argv[1])
for name in ("lease_policy.py", "test_lease_policy.py"):
    data = (root / name).read_bytes()
    ast.parse(data.decode("utf-8"), filename=name)
    print(f"PASS: syntax {name}")
for name in ("preparation.py", "lease_policy.py", "test_lease_policy.py"):
    digest = hashlib.sha256((root / name).read_bytes()).hexdigest()
    print(f"{name} {digest}")
PY

(
  cd "$OUT"
  python3 -B -m unittest -v test_lease_policy.py
)

(
  cd "$OUT"
  sha256sum preparation.py lease_policy.py test_lease_policy.py > SHA256SUMS
  sha256sum -c SHA256SUMS
)

echo "Candidate workspace: $OUT"
echo "Lease policy mock tests: 16/16 PASS"
echo "Database connections: NONE"
echo "SQL executed: NONE"
echo "Notification delivery: NONE"
echo "Production deployment: HOLD"
echo "MEDLYNK 2.0: OUTSIDE SCOPE"
