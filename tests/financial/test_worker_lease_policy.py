import unittest
from workers.lease_policy import (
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
