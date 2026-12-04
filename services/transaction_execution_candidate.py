
"""Offline transaction lifecycle candidate. Not production integrated."""

class AuthorizationRejected(Exception):
    pass

class CommitOutcomeUnknown(Exception):
    pass

class RollbackFailed(Exception):
    pass

def execute_transaction(begin, authorize, operation):
    tx = begin()
    try:
        if authorize(tx) is not True:
            raise AuthorizationRejected("Authorization denied")
        result = operation(tx)
    except BaseException:
        try:
            tx.rollback()
        except BaseException as error:
            raise RollbackFailed("Rollback failed") from error
        raise

    try:
        tx.commit()
    except BaseException as error:
        try:
            tx.rollback()
        except BaseException:
            pass
        raise CommitOutcomeUnknown(
            "Commit outcome requires reconciliation"
        ) from error

    return result
