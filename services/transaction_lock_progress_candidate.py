"""Offline transaction lock sequence tracker.

Tracks successful repository lock operations.
Does not independently certify database lock ownership.
"""

from services.transaction_lock_order_v4_candidate import (
    validate_lock_plan, lock_key,
)

class LockProgressDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise LockProgressDenied("Transaction lock progress rejected")

class LockProgress:
    def __init__(self, plan):
        self._plan = validate_lock_plan(plan)
        self._position = 0
        self._closed = False
        self._failed = False
        self._running = False

    def _require_active(self):
        require(not self._closed)
        require(not self._failed)
        require(not self._running)

    def acquire(self, resource, identity, qualifier, operation):
        self._require_active()
        try:
            key = lock_key(resource, identity, qualifier)
            require(self._position < len(self._plan))
            require(key == self._plan[self._position])
            require(callable(operation))
            self._running = True
            result = operation()
            self._position += 1
            return result
        except BaseException:
            self._failed = True
            raise
        finally:
            self._running = False

    def require_acquired(self, resource, identity, qualifier=None):
        self._require_active()
        key = lock_key(resource, identity, qualifier)
        require(key in self._plan[:self._position])
        return True

    def require_next(self, resource, identity, qualifier=None):
        self._require_active()
        require(self._position < len(self._plan))
        require(lock_key(resource, identity, qualifier)
                == self._plan[self._position])
        return True

    def require_complete(self):
        self._require_active()
        require(self._position == len(self._plan))
        return True

    def close(self):
        require(not self._running)
        self._closed = True
