"""GETMAN external authentication composition."""

from .external_config import build_external_config
from .datalogger_connection_candidate import (
    create_connection_factory,
)
from .datalogger_repository_candidate import (
    DataloggerAuthRepository,
)
from .authentication_adapter import (
    ExternalAuthenticationAdapter,
)
from .link_repository import lookup_external_link


def external_auth_config(settings):

    return build_external_config(
        enabled=settings.external_auth_enabled,
        credential_file=(
            settings.external_auth_credential_file
        ),
    )


def build_external_authenticator(
    *,
    settings,
    engine,
    connect,
    dictionary_cursor,
):

    config = external_auth_config(settings)

    if config.enabled is not True:
        return None

    factory = create_connection_factory(
        str(config.credential_file),
        connect=connect,
        dictionary_cursor=dictionary_cursor,
    )

    repository = DataloggerAuthRepository(factory)

    def lookup(**kwargs):

        with engine.connect() as conn:

            return lookup_external_link(
                conn,
                **kwargs,
            )

    return ExternalAuthenticationAdapter(
        repository=repository,
        link_lookup=lookup,
    )
