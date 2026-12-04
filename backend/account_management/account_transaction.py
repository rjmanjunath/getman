class TransactionStateError(RuntimeError):
    pass


class CommitOutcomeUnknown(RuntimeError):
    pass


def execute_atomic(
    connection_factory,
    authorize,
    operation,
):
    conn = connection_factory()

    try:
        if conn.in_transaction:
            raise TransactionStateError(
                "Existing transaction not permitted"
            )

        try:
            conn.start_transaction(
                isolation_level="READ COMMITTED",
                readonly=False,
            )

            if not conn.in_transaction:
                raise TransactionStateError(
                    "Transaction did not start"
                )

            actor = authorize(conn)

            if actor is None:
                raise PermissionError(
                    "Authorization required"
                )

            with conn.cursor() as cursor:
                result = operation(cursor, actor)

            if not conn.in_transaction:
                raise TransactionStateError(
                    "Transaction ended unexpectedly"
                )

        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise

        try:
            conn.commit()
        except Exception as exc:
            raise CommitOutcomeUnknown(
                "Commit outcome requires verification"
            ) from exc

        return result

    finally:
        conn.close()
