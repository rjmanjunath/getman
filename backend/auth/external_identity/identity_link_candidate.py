"""Offline identity linking policy candidate."""

from dataclasses import dataclass
from .identity_role_policy import authorized_identity_mapping


@dataclass(frozen=True)
class IdentityLink:
    local_user_id: int
    external_user_id: int
    identity_source: str
    external_role: str
    link_status: str
    local_status: str
    local_roles: tuple
    authorization_revision: int


def validate_link(
    identity,
    link,
    *,
    approval_policy
):
    if identity is None or link is None:
        return False

    if identity.source != "data_logger":
        return False

    if link.identity_source != "DATA_LOGGER":
        return False

    if type(link.local_user_id) is not int:
        return False

    if link.local_user_id <= 0:
        return False

    if type(link.external_user_id) is not int:
        return False

    if link.external_user_id != identity.user_id:
        return False

    if identity.user_id == 1 and identity.username != "Administrator":
        return False

    if link.external_role != identity.role:
        return False

    if not authorized_identity_mapping(
        external_user_id=identity.user_id,
        external_role=identity.role,
        local_user_id=link.local_user_id,
        local_roles=link.local_roles,
        link_status=link.link_status,
        local_status=link.local_status,
        identity_source=link.identity_source,
    ):
        return False

    if type(link.authorization_revision) is not int:
        return False

    if link.authorization_revision < 1:
        return False

    if not callable(approval_policy):
        return False

    return approval_policy(identity) is True
