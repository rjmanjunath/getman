"""Offline authentication candidate. Not activated."""

from dataclasses import dataclass
from hmac import compare_digest


@dataclass(frozen=True)
class DataloggerIdentity:
    source: str
    user_id: int
    username: str
    role: str
    approved: int


def normalize_role(value):
    if not isinstance(value, str):
        return None

    roles = {
        "admin": "ADMIN",
        "subadmin": "SUBADMIN",
        "sub admin": "SUBADMIN",
    }

    return roles.get(value.strip().lower())


def mapped_role(value, user_id, username):
    role = normalize_role(value)
    if user_id == 1:
        return "ADMIN" if type(user_id) is int and username == "Administrator" and role == "ADMIN" else None
    return role


def verify_identity(
    rows,
    username,
    password,
    *,
    eligibility_check
):
    if not isinstance(username, str):
        return None

    if not isinstance(password, str):
        return None

    if not 1 <= len(username) <= 100:
        return None

    if not 1 <= len(password.encode("utf-8")) <= 180:
        return None

    if len(rows) != 1:
        return None

    row = rows[0]

    stored = row.get("password")

    if not isinstance(stored, str) or not stored:
        return None

    if not compare_digest(
        stored.encode("utf-8"),
        password.encode("utf-8")
    ):
        return None

    role = mapped_role(row.get("role"), row.get("user_id"), row.get("user_name"))

    if role is None:
        return None

    user_id = row.get("user_id")

    if type(user_id) is not int or user_id <= 0:
        return None

    if row.get("user_name") != username:
        return None

    approved = row.get("approved")
    if type(approved) is not int or approved not in (0, 1):
        return None

    if type(approved) is not int:
        return None

    identity = DataloggerIdentity(
        source='data_logger',
        user_id=user_id,
        username=username,
        role=role,
        approved=approved
    )

    if eligibility_check(identity) is not True:
        return None

    return identity
