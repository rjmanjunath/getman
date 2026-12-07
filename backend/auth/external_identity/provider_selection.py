"""Select external authentication provider without fallback."""

import os


def external_provider(settings):

    flag = os.environ.get(
        "LOCAL_EXTERNAL_AUTH_ENABLED",
        "false",
    )

    if flag not in ("true", "false"):
        raise RuntimeError(
            "Invalid local external authentication flag"
        )

    if flag == "true":

        if settings.app_env != "development":
            raise RuntimeError(
                "Local external authentication forbidden"
            )

        if settings.external_auth_enabled is not False:
            raise RuntimeError(
                "Conflicting external authentication providers"
            )

        from backend.database_local import (
            require_local_environment,
        )

        require_local_environment()

        return "LOCAL_SIMULATION"

    if settings.external_auth_enabled is True:
        return "DATA_LOGGER"

    return "DISABLED"
