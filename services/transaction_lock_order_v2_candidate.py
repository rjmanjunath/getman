"""GETMAN unified global locking V2.

Offline structural candidate.
No database connections or lock acquisition.
Not production approved.
"""

LOCK_RANKS = {
    "AUTH_REVISION": 10,
    "USER": 20,
    "SESSION": 30,
    "REFRESH_TOKEN": 40,
    "DEVICE_SLOT": 50,
    "VENDOR": 60,
    "AUCTION": 70,
    "BID": 80,
    "AWARD": 90,
    "TASK": 100,
    "WORKER": 110,
    "MEMBERSHIP": 120,
    "ASSIGNMENT": 130,
    "CANCELLATION": 140,
    "AUTHORIZATION": 150,
    "OFFER": 160,
    "IDEMPOTENCY": 170,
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
        if type(task_type) is not str:
            raise LockOrderRejected("Invalid device slot type.")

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

    for declaration in plan:
        if type(declaration) is not tuple or len(declaration) != 3:
            raise LockOrderRejected("Invalid lock declaration.")

        key = lock_key(*declaration)

        if keys and key <= keys[-1]:
            raise LockOrderRejected(
                "Duplicate or out-of-order lock."
            )

        keys.append(key)

    return tuple(keys)


def require_resources(plan, required):
    keys = validate_lock_plan(plan)

    if type(required) not in (tuple, list) or not required:
        raise LockOrderRejected("Invalid required resources.")

    expected = set()

    for declaration in required:
        if type(declaration) is not tuple or len(declaration) != 3:
            raise LockOrderRejected("Invalid required declaration.")

        key = lock_key(*declaration)

        if key in expected:
            raise LockOrderRejected("Duplicate required resource.")

        expected.add(key)

    if not expected.issubset(set(keys)):
        raise LockOrderRejected("Required resource missing.")

    return keys
