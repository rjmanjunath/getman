"""GETMAN password-free revalidation composition."""

from .runtime_factory import external_auth_config

from .datalogger_connection_candidate import (
    create_connection_factory,
)

from .datalogger_revalidation import (
    DataloggerRevalidationRepository,
)


def build_external_revalidator(
    *,
    settings,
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

    repository = DataloggerRevalidationRepository(
        factory
    )

    return repository.lookup
