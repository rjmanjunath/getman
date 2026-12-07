"""Complete GETMAN account creation input contract."""

import re
from datetime import date
from zoneinfo import ZoneInfo
from datetime import datetime

from backend.auth.passwords_candidate import validate_new_password

from .creation_policy_v2 import ACCOUNT_ROLES
from .final_account_input import AccountInputError


COMMON_FIELDS = {
    "full_name",
    "username",
    "employee_id",
    "date_of_birth",
    "phone",
    "email",
    "password",
    "confirm_password",
}

ROLE_FIELDS = {
    "SUPER_ADMIN": {
        "residential_address",
    },
    "ADMIN": {
        "residential_address",
        "designation",
        "department",
    },
    "SUBADMIN": {
        "residential_address",
        "designation",
        "department",
    },
    "VENDOR": {
        "business_name",
        "business_address",
        "registration_number",
        "gst_number",
        "contact_person",
        "contact_person_mobile",
    },
    "DRIVER": {
        "vendor_id",
        "licence_number",
        "licence_expiry_date",
    },
    "TECHNICIAN": {
        "vendor_id",
        "residential_address",
        "certification_id",
    },
}


def text_field(data, key, maximum, required=True):

    value = data.get(key)

    if value is None and not required:
        return None

    if type(value) is not str:
        raise AccountInputError("Invalid " + key)

    value = value.strip()

    if len(value) > maximum:
        raise AccountInputError("Invalid " + key)

    if required and not value:
        raise AccountInputError("Required " + key)

    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise AccountInputError("Invalid " + key)

    return value or None


def date_field(data, key, required=True):

    value = text_field(data, key, 10, required)

    if value is None:
        return None

    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise AccountInputError("Invalid " + key)

    try:
        return date.fromisoformat(value)
    except ValueError:
        raise AccountInputError("Invalid " + key) from None


def phone_field(data, key, required=True):

    value = text_field(data, key, 30, required)

    if value and not re.fullmatch(r"\+?[0-9]{7,15}", value):
        raise AccountInputError("Invalid " + key)

    return value


def validate_account_input_v2(role, data):

    if type(role) is not str or role not in ACCOUNT_ROLES:
        raise AccountInputError("Invalid account role")

    if type(data) is not dict:
        raise AccountInputError("Invalid account information")

    allowed = COMMON_FIELDS | ROLE_FIELDS[role]

    if set(data) - allowed:
        raise AccountInputError("Unexpected account field")

    result = {
        "full_name": text_field(data, "full_name", 200),
        "username": text_field(data, "username", 100),
        "employee_id": text_field(data, "employee_id", 64),
        "date_of_birth": date_field(data, "date_of_birth"),
        "phone": phone_field(data, "phone"),
        "email": text_field(data, "email", 255),
    }

    if not re.fullmatch(
        r"[A-Za-z0-9_.@-]{3,100}",
        result["username"],
    ):
        raise AccountInputError("Invalid username")

    if not re.fullmatch(
        r"[A-Za-z0-9_.-]{1,64}",
        result["employee_id"],
    ):
        raise AccountInputError("Invalid employee ID")

    if not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+",
        result["email"],
    ):
        raise AccountInputError("Invalid email")

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).date()

    if result["date_of_birth"] >= today:
        raise AccountInputError("Invalid date of birth")

    password = data.get("password")
    confirmation = data.get("confirm_password")

    if type(confirmation) is not str or password != confirmation:
        raise AccountInputError("Invalid password")

    try:
        validate_new_password(password)
    except ValueError:
        raise AccountInputError("Invalid password") from None

    if role in {
        "SUPER_ADMIN",
        "ADMIN",
        "SUBADMIN",
        "TECHNICIAN",
    }:
        result["residential_address"] = text_field(
            data, "residential_address", 1000, False
        )

    if role in {"ADMIN", "SUBADMIN"}:

        for key in ("designation", "department"):
            result[key] = text_field(
                data, key, 100, False
            )

    if role == "VENDOR":

        result["business_name"] = text_field(
            data, "business_name", 255
        )

        result["business_address"] = text_field(
            data, "business_address", 1000
        )

        for key, maximum in (
            ("registration_number", 100),
            ("gst_number", 15),
            ("contact_person", 200),
        ):
            result[key] = text_field(
                data, key, maximum, False
            )

        gst = result["gst_number"]

        if gst is not None and not re.fullmatch(
            r"[A-Za-z0-9]{15}", gst
        ):
            raise AccountInputError("Invalid GST number")

        result["contact_person_mobile"] = phone_field(
            data, "contact_person_mobile", False
        )

    if role in {"DRIVER", "TECHNICIAN"}:

        vendor_id = data.get("vendor_id")

        if vendor_id is not None and (
            type(vendor_id) is not int
            or not 1 <= vendor_id < (1 << 64)
        ):
            raise AccountInputError("Invalid vendor ID")

        result["vendor_id"] = vendor_id

    if role == "DRIVER":

        result["licence_number"] = text_field(
            data, "licence_number", 50
        )

        result["licence_expiry_date"] = date_field(
            data, "licence_expiry_date", False
        )

    if role == "TECHNICIAN":

        result["certification_id"] = text_field(
            data, "certification_id", 100, False
        )

    return result, password
