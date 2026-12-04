"""GETMAN V1 device task contention policy.

OPTION B: one unresolved task per device per task type.

Offline candidate only.
No database access.
Not production approved.
"""

TASK_TYPES = frozenset({
    "GAS_FILLING",
    "SERVICE",
})

RESERVED_STATUSES = frozenset({
    "AWAITING_ASSIGNMENT",
    "OFFERED",
    "ASSIGNED",
    "EN_ROUTE",
    "ON_SITE",
    "IN_PROGRESS",
    "AWAITING_VENDOR_APPROVAL",
    "AWAITING_FINAL_APPROVAL",
    "REJECTED",
})

TERMINAL_STATUSES = frozenset({
    "COMPLETED",
    "CANCELLED",
})

MAX_ID = (1 << 64) - 1


class ContentionRejected(ValueError):
    pass


def validate_id(value):
    if type(value) is not int or not 1 <= value <= MAX_ID:
        raise ContentionRejected("Invalid resource identity.")


def reservation_key(device_reference_id, task_type):
    validate_id(device_reference_id)

    if type(task_type) is not str or task_type not in TASK_TYPES:
        raise ContentionRejected("Invalid task type.")

    return device_reference_id, task_type


def requires_reservation(status, *, terminal_verified=False):
    if type(status) is not str:
        raise ContentionRejected("Invalid task status.")

    if type(terminal_verified) is not bool:
        raise ContentionRejected("Invalid terminal verification.")

    if status in RESERVED_STATUSES:
        return True

    if status in TERMINAL_STATUSES:
        return not terminal_verified

    raise ContentionRejected("Unknown task status.")


def require_slot_available(
    reservations,
    device_reference_id,
    task_type,
    task_id,
):
    key = reservation_key(device_reference_id, task_type)
    validate_id(task_id)

    if type(reservations) is not dict:
        raise ContentionRejected("Invalid reservation snapshot.")

    seen_tasks = set()

    for existing_key, existing_task in reservations.items():
        if type(existing_key) is not tuple or len(existing_key) != 2:
            raise ContentionRejected("Invalid reservation key.")

        reservation_key(*existing_key)
        validate_id(existing_task)

        if existing_task in seen_tasks:
            raise ContentionRejected("Duplicate task reservation.")

        seen_tasks.add(existing_task)

        if existing_task == task_id and existing_key != key:
            raise ContentionRejected("Task reservation identity mismatch.")

    if key in reservations:
        if reservations[key] != task_id:
            raise ContentionRejected("Device task-type slot occupied.")

    return key
