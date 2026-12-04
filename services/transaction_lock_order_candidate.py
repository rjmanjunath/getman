"""GETMAN V1 transaction lock order candidate.

Offline structural validation only.
Does not acquire database locks.
Not production approved.
"""

LOCK_RANKS = {
    "DEVICE_SLOT": 10,
    "VENDOR": 20,
    "AUCTION": 30,
    "BID": 40,
    "AWARD": 50,
    "TASK": 60,
    "USER": 70,
    "WORKER": 80,
    "MEMBERSHIP": 90,
    "ASSIGNMENT": 100,
    "AUTHORIZATION": 110,
    "OFFER": 120,
    "IDEMPOTENCY": 130,
}

MAX_ID = (1 << 64) - 1


class LockOrderRejected(ValueError):
    pass


def lock_key(resource, identity, task_type=None):
    if type(resource) is not str or resource not in LOCK_RANKS:
        raise LockOrderRejected("Unknown lock resource.")

    if type(identity) is not int or not 1 <= identity <= MAX_ID:
        raise LockOrderRejected("Invalid resource identity.")

    discriminator = 0

    if resource == "DEVICE_SLOT":
        if task_type == "GAS_FILLING":
            discriminator = 1
        elif task_type == "SERVICE":
            discriminator = 2
        else:
            raise LockOrderRejected("Invalid device slot type.")
    elif task_type is not None:
        raise LockOrderRejected("Unexpected task type.")

    return LOCK_RANKS[resource], identity, discriminator


def validate_lock_plan(plan):
    if type(plan) not in (tuple, list) or not plan:
        raise LockOrderRejected("Invalid lock plan.")

    keys = []

    for item in plan:
        if type(item) is not tuple or len(item) != 3:
            raise LockOrderRejected("Invalid lock declaration.")

        key = lock_key(*item)

        if keys and key <= keys[-1]:
            raise LockOrderRejected(
                "Duplicate or out-of-order lock."
            )

        keys.append(key)

    return tuple(keys)
