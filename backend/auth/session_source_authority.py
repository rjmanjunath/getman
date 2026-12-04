"""Shared GETMAN session-source authorization policy."""

from .session_binding import SessionBinding, valid_id
from .local_identity_authority import authorize_local_identity
from .external_identity.identity_role_policy import (
    expected_local_role,
)
from .external_identity.link_repository import (
    local_authentication_allowed,
    lookup_external_link,
)
from .external_identity.legacy_approval_candidate import (
    authorize_linked_identity,
)


def authorize_session_source(
    db, *,
    binding,
    user_id,
    account_status,
    roles,
    revision,
    external_enabled,
    external_lookup,
):
    if type(binding) is not SessionBinding:
        return False

    try:
        binding.__post_init__()
    except (ValueError, TypeError):
        return False

    if not valid_id(user_id):
        return False

    if not valid_id(revision):
        return False

    if account_status != "ACTIVE":
        return False

    if type(roles) is not tuple or len(roles) != 1:
        return False

    if type(roles[0]) is not str:
        return False

    if binding.identity_source == "LOCAL":
        return authorize_local_identity(
            db, user_id, roles, revision
        ) is True

    if external_enabled is not True:
        return False

    if not callable(external_lookup):
        return False

    expected_role = expected_local_role(
        binding.external_user_id,
        binding.external_role,
    )

    if expected_role not in ("SUPER_ADMIN", "ADMIN", "SUBADMIN"):
        return False

    if roles != (expected_role,):
        return False

    link = lookup_external_link(
        db,
        identity_source="DATA_LOGGER",
        external_user_id=binding.external_user_id,
    )

    if link is None:
        return False

    if link.local_user_id != user_id:
        return False

    if link.external_role != binding.external_role:
        return False

    if link.authorization_revision != revision:
        return False

    if link.local_roles != roles:
        return False

    if link.link_status != "ACTIVE":
        return False

    if link.local_status != "ACTIVE":
        return False

    identity = external_lookup(
        binding.external_user_id
    )

    return authorize_linked_identity(
        identity, link
    ) is True
