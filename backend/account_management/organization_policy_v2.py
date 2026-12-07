"""GETMAN account organization authorization policy."""

from .creation_policy_v2 import decide_creation


WORKER_ROLES = frozenset({
    "DRIVER",
    "TECHNICIAN",
})


def valid_id(value):

    return (
        type(value) is int
        and 1 <= value < (1 << 64)
    )


def resolve_account_organization(
    *,
    creator_role,
    creator_status,
    target_role,
    requested_vendor_id=None,
    actor_vendor_id=None,
    actor_vendor_status=None,
    target_vendor_status=None,
):

    decide_creation(
        creator_role=creator_role,
        target_role=target_role,
        creator_status=creator_status,
    )

    if target_role not in WORKER_ROLES:

        if requested_vendor_id is not None:
            raise PermissionError(
                "Unexpected vendor organization"
            )

        return None

    if creator_role == "VENDOR":

        if not valid_id(actor_vendor_id):
            raise PermissionError(
                "Vendor organization unavailable"
            )

        if actor_vendor_status != "APPROVED":
            raise PermissionError(
                "Vendor organization not approved"
            )

        if requested_vendor_id is not None:

            if not valid_id(requested_vendor_id):
                raise PermissionError(
                    "Invalid vendor organization"
                )

            if requested_vendor_id != actor_vendor_id:
                raise PermissionError(
                    "Cross-vendor creation denied"
                )

        return actor_vendor_id

    if creator_role == "SUPER_ADMIN":

        if not valid_id(requested_vendor_id):
            raise PermissionError(
                "Approved vendor required"
            )

        if target_vendor_status != "APPROVED":
            raise PermissionError(
                "Vendor organization not approved"
            )

        return requested_vendor_id

    raise PermissionError(
        "Worker creation denied"
    )
