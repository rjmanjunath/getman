from contextlib import contextmanager

class CommitOutcomeUnknown(RuntimeError):
    pass

@contextmanager
def transaction(factory):
    conn = factory()
    primary = None
    try:
        conn.begin()
        yield conn
        try:
            conn.commit()
        except BaseException as exc:
            raise CommitOutcomeUnknown("Commit outcome requires reconciliation; do not retry blindly") from exc
    except BaseException as exc:
        primary = exc
        try:
            conn.rollback()
        except BaseException as cleanup:
            exc.add_note("Rollback failed: " + type(cleanup).__name__)
        raise
    finally:
        try:
            conn.close()
        except BaseException as cleanup:
            if primary is not None:
                primary.add_note("Close failed: " + type(cleanup).__name__)
            else:
                # Commit succeeded; cleanup failure must not imply rollback.
                import warnings
                warnings.warn("Connection close failed after commit", RuntimeWarning)
