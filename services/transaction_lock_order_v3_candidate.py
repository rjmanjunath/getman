"""Offline explicit-lock ordering candidate; not a database lock manager.
Revision gates precede account/session locks. Task gates precede generations.
Assignment before cancellation/authorization/offer is provisional: all writers
must migrate together. Implicit FK/index locks and replay lookup need review.
"""
LOCK_RANKS = dict(AUTH_REVISION=10, USER=20, SESSION=30, REFRESH_TOKEN=40,
                  DEVICE_SLOT=50, VENDOR=60, AUCTION=70, BID=80, AWARD=90,
                  TASK=100, WORKER=110, MEMBERSHIP=120, ASSIGNMENT=130,
                  CANCELLATION=140, OFFER_GENERATION=145, AUTHORIZATION=150,
                  OFFER=160, IDEMPOTENCY=170)
MAX_ID = 2**64 - 1

def number(value, zero=False):
    if type(value) is not int or not (int(not zero) <= value <= MAX_ID):
        raise ValueError('invalid numeric identity')
    return value

def ascii_id(value):
    if type(value) is not str or not 1 <= len(value) <= 128 or any(not 33 <= ord(c) <= 126 for c in value):
        raise ValueError('invalid ASCII identity')
    return value.encode('ascii')

def lock_key(resource, identity, qualifier=None):
    if type(resource) is not str or resource not in LOCK_RANKS:
        raise ValueError('unknown resource')
    rank = LOCK_RANKS[resource]
    if resource == 'DEVICE_SLOT':
        if qualifier not in ('GAS_FILLING', 'SERVICE'):
            raise ValueError('invalid task type')
        return rank, number(identity), 1 if qualifier == 'GAS_FILLING' else 2
    if resource == 'OFFER_GENERATION':
        return rank, number(identity), number(qualifier, zero=True)
    if resource == 'IDEMPOTENCY':
        return rank, number(identity), ascii_id(qualifier)
    if qualifier is not None:
        raise ValueError('unexpected qualifier')
    if resource in ('SESSION', 'REFRESH_TOKEN'):
        return rank, ascii_id(identity), 0
    return rank, number(identity), 0

def validate_lock_plan(plan):
    if type(plan) not in (tuple, list) or not plan:
        raise ValueError('empty or invalid plan')
    keys = []
    for item in plan:
        if type(item) not in (tuple, list) or len(item) != 3:
            raise ValueError('invalid declaration')
        keys.append(lock_key(*item))
    if any(a >= b for a, b in zip(keys, keys[1:])):
        raise ValueError('duplicate or out-of-order lock')
    return tuple(keys)

def require_resources(plan, required):
    actual = set(validate_lock_plan(plan))
    needed = validate_lock_plan(required)
    if not set(needed) <= actual:
        raise ValueError('missing required resource')
    return True
