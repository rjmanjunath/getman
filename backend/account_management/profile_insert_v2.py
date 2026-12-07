"""Atomic GETMAN account profile insertion."""

from datetime import date

from sqlalchemy import text

from .organization_policy_v2 import valid_id


def insert_account_profile(
    conn,
    *,
    user_id,
    organization_id,
    profile,
):

    if not conn.in_transaction():
        raise RuntimeError(
            "Active account transaction required"
        )

    if not valid_id(user_id):
        raise ValueError("Invalid user ID")

    if organization_id is not None:
        if not valid_id(organization_id):
            raise ValueError(
                "Invalid organization ID"
            )

    if type(profile) is not dict:
        raise ValueError("Invalid profile")

    employee_id = profile.get("employee_id")
    birth_date = profile.get("date_of_birth")

    if (
        type(employee_id) is not str
        or not 1 <= len(employee_id) <= 64
    ):
        raise ValueError("Invalid employee ID")

    if type(birth_date) is not date:
        raise ValueError("Invalid date of birth")

    result = conn.execute(
        text("""
            INSERT INTO user_profiles (
                user_id,
                organization_vendor_id,
                employee_id,
                date_of_birth,
                residential_address,
                designation,
                department
            )
            VALUES (
                :user_id,
                :organization_vendor_id,
                :employee_id,
                :date_of_birth,
                :residential_address,
                :designation,
                :department
            )
        """),
        {
            "user_id": user_id,
            "organization_vendor_id": organization_id,
            "employee_id": employee_id,
            "date_of_birth": birth_date,
            "residential_address":
                profile.get("residential_address"),
            "designation":
                profile.get("designation"),
            "department":
                profile.get("department"),
        },
    )

    if result.rowcount != 1:
        raise RuntimeError(
            "Account profile insertion failed"
        )
