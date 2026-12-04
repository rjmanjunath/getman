from pymysql.err import OperationalError
from .reservation import OutcomeUnknown, reserve, require

def reserve_with_retry(factory, actor, session, vendor, currency, reference, payable_ids):
    # Only the reservation writer: no external callbacks or provider effects.
    require(isinstance(payable_ids,(list,tuple)), 'payables')
    ids=tuple(payable_ids)
    for n in range(3):
        try:
            return reserve(factory,actor,session,vendor,currency,reference,ids)
        except OutcomeUnknown:
            raise
        except OperationalError as exc:
            if not exc.args or exc.args[0]!=1213 or n==2:
                raise
