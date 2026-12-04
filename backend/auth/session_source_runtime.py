"""Runtime bridge for source-bound session authorization."""

from .session_binding import SessionBinding

from .session_source_authority import (
    authorize_session_source,
)

from .external_identity.revalidation_runtime import (
    build_external_revalidator,
)


def authorize_bound_session(
    db, *,
    binding,
    user_id,
    account_status,
    roles,
    revision,
):
    if type(binding) is not SessionBinding:
        return False

    enabled = False
    lookup = None

    if binding.identity_source == "DATA_LOGGER":

        from backend.config import get_settings
        from pymysql import connect
        from pymysql.cursors import DictCursor

        settings = get_settings()

        enabled = settings.external_auth_enabled

        if enabled is not True:
            return False

        lookup = build_external_revalidator(
            settings=settings,
            connect=connect,
            dictionary_cursor=DictCursor,
        )

        if not callable(lookup):
            return False

    return authorize_session_source(
        db,
        binding=binding,
        user_id=user_id,
        account_status=account_status,
        roles=roles,
        revision=revision,
        external_enabled=enabled,
        external_lookup=lookup,
    ) is True
