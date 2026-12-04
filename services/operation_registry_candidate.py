"""GETMAN V1 - Canonical operation registry candidate.

Offline policy metadata only. Registration never grants access.
"""

from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class OperationDefinition:
    code: str
    allowed_roles: frozenset[str]
    resource_kind: str


# Explicitly supported application operation definitions.
OPERATIONS = MappingProxyType({
    # Read eligibility never bypasses resource or field scope.
    "DEVICE_READ": OperationDefinition(
        "DEVICE_READ", frozenset({
            "ADMIN", "SUBADMIN", "VENDOR", "DRIVER", "TECHNICIAN",
        }), "DEVICE"),
    "DASHBOARD_READ": OperationDefinition(
        "DASHBOARD_READ", frozenset({
            "ADMIN", "SUBADMIN",
        }), "DASHBOARD"),
    "PAYOUT": OperationDefinition(
        "PAYOUT", frozenset({"ADMIN"}), "PAYOUT"),
    "REFUND": OperationDefinition(
        "REFUND", frozenset({"ADMIN"}), "PAYMENT"),
    "FINANCIAL_ADJUSTMENT": OperationDefinition(
        "FINANCIAL_ADJUSTMENT", frozenset({"ADMIN"}), "FINANCIAL_RECORD"),
    "BLACKLIST": OperationDefinition(
        "BLACKLIST", frozenset({"ADMIN"}), "VENDOR"),
})


def get_operation(code):
    """Reject unknown or malformed operation identifiers."""
    if type(code) is not str:
        return None
    return OPERATIONS.get(code)
