"""Transaction lifecycle with independent cleanup reporting.

Requires a trusted dedicated, non-pooled connection factory.
Cleanup errors must never trigger automatic transaction retry.
"""

from services.transaction_cursor_lifecycle_candidate import (
    TransactionContext, TransactionLifecycleDenied,
)
from services.transaction_execution_candidate import execute_transaction

class TransactionContextV2(TransactionContext):
    def __init__(self, connection):
        super().__init__(connection)
        self._startup_attempted = False

    def begin(self):
        if self._closed or self._active or self._startup_attempted:
            raise TransactionLifecycleDenied("Invalid transaction state")
        if self._connection.in_transaction is not False:
            raise TransactionLifecycleDenied("Connection already active")
        self._startup_attempted = True
        return super().begin()

    def close_collect(self):
        if self._closed:
            return ()
        self._closed = True
        errors = []

        def attempt(label, operation):
            try:
                operation()
            except BaseException as error:
                errors.append((label, type(error).__name__))

        def rollback_if_needed():
            if self._active or self._connection.in_transaction is not False:
                self._connection.rollback()

        if self._startup_attempted:
            attempt("ROLLBACK", rollback_if_needed)

        self._active = False
        if self._cursor is not None:
            attempt("CURSOR_CLOSE", self._cursor.close)

        attempt("CONNECTION_CLOSE", self._connection.close)
        self._cursor = None
        return tuple(errors)

    def close(self):
        return self.close_collect()

def run_transaction(connection_factory, authorize, operation):
    context = TransactionContextV2(connection_factory())
    try:
        result = execute_transaction(
            context.begin, authorize, operation
        )
    except BaseException as error:
        cleanup = context.close_collect()
        if cleanup:
            error.transaction_cleanup_errors = cleanup
        raise

    cleanup = context.close_collect()
    return {
        "outcome": "COMMITTED",
        "result": result,
        "cleanup_errors": cleanup,
    }
