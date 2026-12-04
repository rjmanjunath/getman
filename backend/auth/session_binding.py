"""Offline GETMAN session identity-source policy."""

from dataclasses import dataclass

MAX_ID = (1 << 64) - 1


def valid_id(value):
    return (
        type(value) is int
        and 1 <= value <= MAX_ID
    )


@dataclass(frozen=True, slots=True)
class SessionBinding:

    identity_source: str
    external_user_id: int | None = None
    external_role: str | None = None

    def __post_init__(self):

        if type(self.identity_source) is not str:
            raise ValueError("Invalid identity source")

        if self.identity_source == "LOCAL":

            if (
                self.external_user_id is not None
                or self.external_role is not None
            ):
                raise ValueError("Invalid local binding")

        elif self.identity_source == "DATA_LOGGER":

            if not valid_id(self.external_user_id):
                raise ValueError("Invalid external identity")

            if (
                type(self.external_role) is not str
                or self.external_role not in (
                    "ADMIN", "SUBADMIN"
                )
            ):
                raise ValueError("Invalid external role")

            if self.external_user_id == 1 and self.external_role != "ADMIN":
                raise ValueError("Invalid reserved identity role")

        else:
            raise ValueError("Invalid identity source")


def parse_session_binding(
    identity_source,
    external_user_id,
    external_role,
):

    try:

        return SessionBinding(
            identity_source,
            external_user_id,
            external_role,
        )

    except (ValueError, TypeError):
        return None


def binding_matches(expected, actual):

    return (
        type(expected) is SessionBinding
        and type(actual) is SessionBinding
        and expected == actual
    )
