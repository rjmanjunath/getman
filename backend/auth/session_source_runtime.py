"""Runtime bridge for source-bound session authorization."""

from .session_binding import SessionBinding

from .session_source_authority import (
    authorize_session_source,
)

from .external_identity.provider_runtime import (
    build_selected_revalidator,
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
        settings = get_settings()

        lookup = build_selected_revalidator(
            settings=settings,
        )

        if not callable(lookup):
            return False

        enabled = True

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
