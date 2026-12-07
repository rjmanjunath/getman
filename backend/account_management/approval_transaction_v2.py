"""Connection-aware adapter for existing atomic transactions."""

from .account_transaction import execute_atomic


def execute_connection_atomic(
    connection_factory,
    authorize,
    operation,
):

    if not all(callable(value) for value in (
        connection_factory,
        authorize,
        operation,
    )):
        raise TypeError("Invalid transaction dependencies")

    connection = None

    def factory():

        nonlocal connection

        if connection is not None:
            raise RuntimeError("Connection already allocated")

        connection = connection_factory()

        return connection

    def cursor_operation(cursor, actor):

        if connection is None:
            raise RuntimeError("Connection unavailable")

        if connection.in_transaction is not True:
            raise RuntimeError("Active transaction required")

        return operation(connection, actor)

    return execute_atomic(
        factory,
        authorize,
        cursor_operation,
    )
