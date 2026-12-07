"""Trusted role-specific profile dispatch."""

from .organization_policy_v2 import valid_id

from .role_profile_insert_v2 import (
    insert_vendor_profile,
    insert_driver_profile,
    insert_technician_profile,
)


def write_role_profile(
    cursor,
    *,
    role,
    vendor_id,
    worker_id,
    data,
):

    if role == "VENDOR":

        if not valid_id(vendor_id) or worker_id is not None:
            raise ValueError("Invalid vendor profile identity")

        insert_vendor_profile(
            cursor,
            vendor_id=vendor_id,
            data=data,
        )

    elif role in ("DRIVER","TECHNICIAN"):

        if not valid_id(vendor_id) or not valid_id(worker_id):
            raise ValueError("Invalid worker profile identity")

        writer = (
            insert_driver_profile
            if role == "DRIVER"
            else insert_technician_profile
        )

        writer(
            cursor,
            worker_id=worker_id,
            data=data,
        )

    elif role in ("SUPER_ADMIN","ADMIN","SUBADMIN"):

        if vendor_id is not None or worker_id is not None:
            raise ValueError("Unexpected related identity")

    else:

        raise PermissionError("Unsupported account role")
