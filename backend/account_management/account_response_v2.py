"""Public response contract for account creation."""

import re
from datetime import datetime

ROLES = {
    "SUPER_ADMIN",
    "ADMIN",
    "SUBADMIN",
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
}

MAX_ID = 18446744073709551615


def public_identifier(value):

    if type(value) is not int:
        raise ValueError("Invalid internal identifier")

    if not 1 <= value <= MAX_ID:
        raise ValueError("Invalid internal identifier")

    return str(value)


def reference_identifier(value,role):

    if type(value) is not str:
        raise ValueError("Invalid public reference")

    if len(value) > 40:
        raise ValueError("Invalid public reference")

    pattern = (
        re.escape(role)
        + r"-([0-9]{8})-([0-9]{6,20})"
    )

    match = re.fullmatch(pattern,value)

    if match is None:
        raise ValueError("Invalid public reference")

    date,serial = match.groups()

    datetime.strptime(date,"%Y%m%d")

    number = int(serial)

    if not 1 <= number <= MAX_ID:
        raise ValueError("Invalid reference sequence")

    if serial != str(number).zfill(6):
        raise ValueError("Invalid reference format")

    return value


def build_account_response(result):

    if type(result) is not dict:
        raise ValueError("Invalid account result")

    role = result["role"]
    status = result["status"]
    approval = result["approval_required"]
    approval_role = result["approval_role"]

    if role not in ROLES:
        raise ValueError("Invalid account role")

    if status not in {"ACTIVE","PENDING"}:
        raise ValueError("Invalid account status")

    if type(approval) is not bool:
        raise ValueError("Invalid approval state")

    if approval != (status == "PENDING"):
        raise ValueError("Inconsistent approval state")

    if approval_role != ("ADMIN" if approval else None):
        raise ValueError("Invalid approval authority")

    response = {
        "user_id":public_identifier(result["user_id"]),
        "role":role,
        "status":status,
        "approval_required":approval,
        "approval_role":approval_role,
        "vendor_id":None,
        "worker_id":None,
        "public_id":None,
    }

    vendor_id = result["vendor_id"]
    worker_id = result["worker_id"]
    reference = result["public_id"]

    if role == "VENDOR":

        if worker_id is not None:
            raise ValueError("Unexpected worker identifier")

        response["vendor_id"] = public_identifier(vendor_id)
        response["public_id"] = reference_identifier(
            reference,role
        )

    elif role in {"DRIVER","TECHNICIAN"}:

        response["worker_id"] = public_identifier(worker_id)
        response["public_id"] = reference_identifier(
            reference,role
        )

        if vendor_id is not None:
            response["vendor_id"] = public_identifier(
                vendor_id
            )

    else:

        if any(
            value is not None
            for value in (vendor_id,worker_id,reference)
        ):
            raise ValueError("Unexpected entity identifiers")

    return response
