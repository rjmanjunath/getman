"""Validate partial corrections using account creation rules."""

import re

from datetime import datetime
from zoneinfo import ZoneInfo

from .account_input_v2 import (
    text_field,
    date_field,
    phone_field,
    AccountInputError,
)

from .correction_fields_v2 import (
    validate_correction_fields,
)


TEXT_RULES = {
    "full_name": (200,True),
    "email": (255,True),
    "business_name": (255,True),
    "business_address": (1000,True),
    "registration_number": (100,False),
    "gst_number": (15,False),
    "contact_person": (200,False),
    "licence_number": (50,True),
    "residential_address": (1000,False),
    "certification_id": (100,False),
}


def validate_correction_input(role,data):

    data = validate_correction_fields(role,data)

    result = {}

    for key in data:

        if key in TEXT_RULES:

            maximum,required = TEXT_RULES[key]

            value = text_field(
                data,key,maximum,required
            )

        elif key == "phone":

            value = phone_field(data,key,True)

        elif key == "contact_person_mobile":

            value = phone_field(data,key,False)

        elif key == "date_of_birth":

            value = date_field(data,key,True)

            today = datetime.now(
                ZoneInfo("Asia/Kolkata")
            ).date()

            if value >= today:

                raise AccountInputError(
                    "Invalid date of birth"
                )

        elif key == "licence_expiry_date":

            value = date_field(data,key,False)

        else:

            raise AccountInputError(
                "Unsupported correction field"
            )

        if key == "email":

            if not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                value,
            ):

                raise AccountInputError(
                    "Invalid email"
                )

        if key == "gst_number" and value is not None:

            if not re.fullmatch(
                r"[A-Za-z0-9]{15}",value
            ):

                raise AccountInputError(
                    "Invalid GST number"
                )

        result[key] = value

    return result
