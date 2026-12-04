"""External authentication adapter. Offline candidate."""

from dataclasses import dataclass

from .datalogger_auth_candidate import DataloggerIdentity
from .identity_link_candidate import IdentityLink
from .legacy_approval_candidate import (
    legacy_approval_compatible,
    authorize_linked_identity,
)


MAX_ID = (1 << 64) - 1


@dataclass(frozen=True, slots=True)
class ExternalAuthentication:
    local_user_id: int
    external_user_id: int
    identity_source: str
    role: str
    authorization_revision: int


class ExternalAuthenticationAdapter:

    def __init__(
        self,
        *,
        repository,
        link_lookup,
    ):
        if not callable(
            getattr(repository, "authenticate", None)
        ):
            raise TypeError("Authentication repository required")

        if not callable(link_lookup):
            raise TypeError("Identity lookup required")

        self._repository = repository
        self._link_lookup = link_lookup

    def authenticate(self, username, password):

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
            password_bytes = password.encode("utf-8")
        except UnicodeError:
            return None

        if not 1 <= len(password_bytes) <= 180:
            return None

        identity = self._repository.authenticate(
            username,
            password,
            eligibility_check=legacy_approval_compatible,
        )

        if type(identity) is not DataloggerIdentity:
            return None

        if not legacy_approval_compatible(identity):
            return None

        if identity.username != username:
            return None

        if not 1 <= identity.user_id <= MAX_ID:
            return None

        link = self._link_lookup(
            identity_source="DATA_LOGGER",
            external_user_id=identity.user_id,
        )

        if type(link) is not IdentityLink:
            return None

        if not authorize_linked_identity(identity, link):
            return None

        if not 1 <= link.local_user_id <= MAX_ID:
            return None

        if not 1 <= link.authorization_revision <= MAX_ID:
            return None

        return ExternalAuthentication(
            local_user_id=link.local_user_id,
            external_user_id=identity.user_id,
            identity_source="DATA_LOGGER",
            role=identity.role,
            authorization_revision=link.authorization_revision,
        )
