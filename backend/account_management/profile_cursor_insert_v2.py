"""Common profile insertion using the caller's cursor."""

from datetime import date

from .organization_policy_v2 import valid_id


def insert_common_profile(
    cursor,
    *,
    user_id,
    organization_id,
    data,
):

    if not valid_id(user_id):
        raise ValueError("Invalid user ID")

    if organization_id is not None:
        if not valid_id(organization_id):
            raise ValueError(
                "Invalid organization ID"
            )

    if type(data) is not dict:
        raise ValueError("Invalid profile")

    employee_id = data.get("employee_id")
    birth_date = data.get("date_of_birth")

    if (
        type(employee_id) is not str
        or not 1 <= len(employee_id) <= 64
    ):
        raise ValueError("Invalid employee ID")

    if type(birth_date) is not date:
        raise ValueError("Invalid date of birth")

    cursor.execute(
        """
        INSERT INTO user_profiles (
            user_id,
            organization_vendor_id,
            employee_id,
            date_of_birth,
            residential_address,
            designation,
            department
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        """,
        (
            user_id,
            organization_id,
            employee_id,
            birth_date,
            data.get("residential_address"),
            data.get("designation"),
            data.get("department"),
        ),
    )

    if cursor.rowcount != 1:
        raise RuntimeError(
            "Common profile insertion failed"
        )
