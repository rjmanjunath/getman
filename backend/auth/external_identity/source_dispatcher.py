"""Explicit authentication-source isolation."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuthenticationResult:
    local_user_id: int
    role: str
    authorization_revision: int
    identity_source: str


class AuthenticationDispatcher:

    def __init__(
        self, *,
        local_authenticate,
        external_authenticate,
        external_enabled=False,
    ):
        if not callable(local_authenticate):
            raise TypeError("Local authenticator required")

        if not callable(external_authenticate):
            raise TypeError("External authenticator required")

        if type(external_enabled) is not bool:
            raise TypeError("Explicit enable flag required")

        self.local_authenticate = local_authenticate
        self.external_authenticate = external_authenticate
        self.external_enabled = external_enabled

    def authenticate(
        self, *,
        source,
        username,
        password
    ):
        if type(source) is not str:
            return None

        if type(username) is not str:
            return None

        if type(password) is not str:
            return None

        if not 1 <= len(username) <= 100:
            return None

        if not username.strip():
            return None

        try:
            username.encode("utf-8")
            size = len(password.encode("utf-8"))
        except UnicodeError:
            return None

        if source == "LOCAL":
            if not 1 <= size <= 72:
                return None

            return self.local_authenticate(
                username, password
            )

        if source == "DATA_LOGGER":
            if self.external_enabled is not True:
                return None

            if not 1 <= size <= 180:
                return None

            return self.external_authenticate(
                username, password
            )

        return None
