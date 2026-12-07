"""Independent GETMAN local identity authority."""

from .external_identity.link_repository import (
    local_authentication_allowed,
    lookup_external_link,
)

from .external_identity.identity_role_policy import (
    authorized_identity_mapping,
    valid_identity_id,
)

from .business_eligibility import business_eligible

from .external_identity.legacy_approval_candidate import (
    authorize_linked_identity,
)

from .external_identity.revalidation_runtime import (
    build_external_revalidator,
)


def revalidate_reserved_administrator(link):
    try:
        from backend.config import get_settings
        from pymysql import connect
        from pymysql.cursors import DictCursor

        settings = get_settings()

        if settings.external_auth_enabled is not True:
            return False

        lookup = build_external_revalidator(
            settings=settings,
            connect=connect,
            dictionary_cursor=DictCursor,
        )

        if not callable(lookup):
            return False

        identity = lookup(1)

        if identity is None:
            return False

        return authorize_linked_identity(
            identity, link
        ) is True

    except Exception:
        return False



def authorize_local_identity(db, uid, roles, revision):
    if not valid_identity_id(uid):
        return False

    if not valid_identity_id(revision):
        return False

    if type(roles) not in (tuple, list):
        return False

    roles = tuple(roles)

    if len(roles) != 1:
        return False

    if roles == ("SUPER_ADMIN",):
        from backend.auth.local_super_admin_v2 import (
            authorize_local_super_admin_v2,
        )

        return authorize_local_super_admin_v2(
            db, uid, revision
        )


    if not local_authentication_allowed(db, uid):
        return False

    return business_eligible(db, uid, roles) is True
