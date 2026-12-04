"""Confirmed Option A. Offline candidate only."""

from .datalogger_auth_candidate import DataloggerIdentity
from .identity_link_candidate import IdentityLink
from .identity_link_candidate import validate_link


def legacy_approval_compatible(identity):

    if not isinstance(identity, DataloggerIdentity):
        return False

    if identity.source != "data_logger":
        return False

    if type(identity.user_id) is not int:
        return False

    if identity.user_id <= 0:
        return False

    if identity.user_id == 1 and (identity.role != "ADMIN" or identity.username != "Administrator"):
        return False

    if identity.role not in ("ADMIN", "SUBADMIN"):
        return False

    if not isinstance(identity.username, str):
        return False

    if not identity.username.strip():
        return False

    if type(identity.approved) is not int:
        return False

    return identity.approved in (0, 1)


def authorize_linked_identity(identity, link):

    if not isinstance(identity, DataloggerIdentity):
        return False

    if not isinstance(link, IdentityLink):
        return False

    return validate_link(
        identity,
        link,
        approval_policy=legacy_approval_compatible
    )
