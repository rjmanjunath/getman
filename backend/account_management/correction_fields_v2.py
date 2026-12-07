"""Explicit allowlist for rejected-account profile corrections."""

COMMON_FIELDS = frozenset({
    "full_name",
    "phone",
    "email",
    "date_of_birth",
})

ROLE_FIELDS = {
    "VENDOR":frozenset({
        "business_name",
        "business_address",
        "registration_number",
        "gst_number",
        "contact_person",
        "contact_person_mobile",
    }),

    "DRIVER":frozenset({
        "licence_number",
        "licence_expiry_date",
    }),

    "TECHNICIAN":frozenset({
        "residential_address",
        "certification_id",
    }),
}


def allowed_correction_fields(role):

    if type(role) is not str or role not in ROLE_FIELDS:
        raise ValueError("Unsupported correction role")

    return COMMON_FIELDS | ROLE_FIELDS[role]


def validate_correction_fields(role,data):

    allowed = allowed_correction_fields(role)

    if type(data) is not dict or not data:
        raise ValueError("Correction fields required")

    if any(
        type(key) is not str or key not in allowed
        for key in data
    ):
        raise ValueError("Protected or unsupported field")

    # Field-value validation is performed separately
    # before any database write.

    return dict(data)
