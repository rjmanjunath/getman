"""GETMAN account creation authorization policy.

Pure policy module.
Database and HTTP integration are separate.
"""

from dataclasses import dataclass


ACCOUNT_ROLES = frozenset({
    "SUPER_ADMIN",
    "ADMIN",
    "SUBADMIN",
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})


CREATION_MATRIX = {
    "SUPER_ADMIN": ACCOUNT_ROLES,

    "ADMIN": frozenset({
        "SUBADMIN",
        "VENDOR",
    }),

    "SUBADMIN": frozenset({
        "VENDOR",
    }),

    "VENDOR": frozenset({
        "DRIVER",
        "TECHNICIAN",
    }),
}


@dataclass(frozen=True, slots=True)
class CreationDecision:

    target_role: str

    user_status: str

    approval_required: bool

    approval_role: str | None

    vendor_status: str | None = None

    worker_approval_status: str | None = None

    membership_status: str | None = None

    availability_status: str | None = None


def decide_creation(
    *,
    creator_role: str,
    target_role: str,
    creator_status: str,
) -> CreationDecision:

    if type(creator_role) is not str:
        raise PermissionError("Creation denied")

    if type(target_role) is not str:
        raise PermissionError("Creation denied")

    if creator_status != "ACTIVE":
        raise PermissionError("Creation denied")

    allowed = CREATION_MATRIX.get(
        creator_role,
        frozenset(),
    )

    if target_role not in allowed:
        raise PermissionError("Creation denied")

    pending = creator_role in {
        "SUBADMIN",
        "VENDOR",
    }

    worker = target_role in {
        "DRIVER",
        "TECHNICIAN",
    }

    return CreationDecision(
        target_role=target_role,

        user_status=(
            "PENDING" if pending else "ACTIVE"
        ),

        approval_required=pending,

        approval_role=(
            "ADMIN" if pending else None
        ),

        vendor_status=(
            ("PENDING" if pending else "APPROVED")
            if target_role == "VENDOR"
            else None
        ),

        worker_approval_status=(
            ("PENDING" if pending else "APPROVED")
            if worker else None
        ),

        membership_status=(
            ("PENDING" if pending else "ACTIVE")
            if worker else None
        ),

        availability_status=(
            "OFFLINE" if worker else None
        ),
    )
