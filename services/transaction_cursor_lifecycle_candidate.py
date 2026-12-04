"""Offline MySQL transaction lifecycle candidate.

Requires a trusted factory returning a clean, dedicated
MySQL Connector/Python compatible connection.
"""

from services.transaction_execution_candidate import execute_transaction

class TransactionLifecycleDenied(RuntimeError):
    pass

class TransactionContext:
    def __init__(self, connection):
        self._connection = connection
        self._cursor = None
        self._active = False
        self._closed = False

    def begin(self):
        if self._closed or self._active:
            raise TransactionLifecycleDenied("Invalid transaction state")
        if self._connection.in_transaction is not False:
            raise TransactionLifecycleDenied("Connection already active")
        self._connection.start_transaction(
            isolation_level="READ COMMITTED",
            readonly=False,
        )
        self._active = True
        if self._connection.in_transaction is not True:
            raise TransactionLifecycleDenied("Transaction not active")
        self._cursor = self._connection.cursor(dictionary=True)
        return self

    @property
    def cursor(self):
        self.require_active()
        return self._cursor

    def require_active(self):
        if (self._closed or not self._active
                or self._connection.in_transaction is not True):
            raise TransactionLifecycleDenied("Inactive transaction")
        return True

    def commit(self):
        self.require_active()
        self._connection.commit()
        self._active = False

    def rollback(self):
        if self._closed:
            raise TransactionLifecycleDenied("Closed transaction")
        self._connection.rollback()
        self._active = False

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            if self._active:
                self._connection.rollback()
        finally:
            self._active = False
            try:
                if self._cursor is not None:
                    self._cursor.close()
            finally:
                self._connection.close()

def run_transaction(connection_factory, authorize, operation):
    context = TransactionContext(connection_factory())
    try:
        return execute_transaction(context.begin, authorize, operation)
    finally:
        context.close()
