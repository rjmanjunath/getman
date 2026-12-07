"""Development-only external authentication composition."""

from backend.database_local import (
    require_local_environment,
)

from .local_repository import (
    LocalExternalRepository,
)

from .authentication_adapter import (
    ExternalAuthenticationAdapter,
)

from .link_repository import (
    lookup_external_link,
)


def build_local_external_authenticator(*, engine):

    require_local_environment()

    repository = LocalExternalRepository()

    def lookup(**kwargs):

        require_local_environment()

        with engine.connect() as conn:
            return lookup_external_link(
                conn,
                **kwargs,
            )

    return ExternalAuthenticationAdapter(
        repository=repository,
        link_lookup=lookup,
    )


def build_local_external_revalidator():

    require_local_environment()

    repository = LocalExternalRepository()

    return repository.lookup
