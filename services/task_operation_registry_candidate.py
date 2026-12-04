
"""Offline task operation registry. Registration is not authorization."""

from types import MappingProxyType

TASK_OPERATIONS = MappingProxyType({
    "GAS_TASK_CLAIM": (
        frozenset({"DRIVER"}), "GAS_FILLING", True
    ),
    "GAS_TASK_CANCEL_ASSIGNMENT": (
        frozenset({"DRIVER"}), "GAS_FILLING", True
    ),
    "GAS_TASK_AUTHORIZE_REASSIGNMENT": (
        frozenset({"ADMIN", "VENDOR"}), "GAS_FILLING", True
    ),
    "SERVICE_TASK_ASSIGN_TECHNICIAN": (
        frozenset({"VENDOR"}), "SERVICE", True
    ),
    "TASK_READ": (
        frozenset({"ADMIN", "SUBADMIN", "VENDOR",
                   "DRIVER", "TECHNICIAN"}), None, False
    ),
})

def role_eligible(operation, role, task_type):
    if any(type(v) is not str
           for v in (operation, role, task_type)):
        return False
    if task_type not in ("GAS_FILLING", "SERVICE"):
        return False
    rule = TASK_OPERATIONS.get(operation)
    if rule is None:
        return False
    roles, required_type, mutation = rule
    if role not in roles:
        return False
    if required_type is not None and task_type != required_type:
        return False
    if role == "DRIVER" and task_type != "GAS_FILLING":
        return False
    if role == "TECHNICIAN" and task_type != "SERVICE":
        return False
    return True
