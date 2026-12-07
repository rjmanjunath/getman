"""Shared external authentication runtime."""

from .provider_selection import external_provider


def build_selected_authenticator(*, settings, engine):

    provider = external_provider(settings)

    if provider == "DISABLED":
        return None

    if provider == "LOCAL_SIMULATION":

        from .local_runtime import (
            build_local_external_authenticator,
        )

        return build_local_external_authenticator(
            engine=engine,
        )

    from pymysql import connect
    from pymysql.cursors import DictCursor

    from .runtime_factory import (
        build_external_authenticator,
    )

    return build_external_authenticator(
        settings=settings,
        engine=engine,
        connect=connect,
        dictionary_cursor=DictCursor,
    )


def build_selected_revalidator(*, settings):

    provider = external_provider(settings)

    if provider == "DISABLED":
        return None

    if provider == "LOCAL_SIMULATION":

        from .local_runtime import (
            build_local_external_revalidator,
        )

        return build_local_external_revalidator()

    from pymysql import connect
    from pymysql.cursors import DictCursor

    from .revalidation_runtime import (
        build_external_revalidator,
    )

    return build_external_revalidator(
        settings=settings,
        connect=connect,
        dictionary_cursor=DictCursor,
    )
