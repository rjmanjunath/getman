"""GETMAN permanent external identity role policy."""

MAX_ID = (1 << 64) - 1


def valid_identity_id(value):
    return type(value) is int and 1 <= value <= MAX_ID


def expected_local_role(external_user_id, external_role):
    if not valid_identity_id(external_user_id):
        return None

    if type(external_role) is not str:
        return None

    if external_user_id == 1:
        return "SUPER_ADMIN" if external_role == "ADMIN" else None

    if external_role in ("ADMIN", "SUBADMIN"):
        return external_role

    return None


def authorized_identity_mapping(
    *,
    external_user_id,
    external_role,
    local_user_id,
    local_roles,
    link_status,
    local_status,
    identity_source,
):
    if identity_source != "DATA_LOGGER":
        return False

    if not valid_identity_id(local_user_id):
        return False

    if link_status != "ACTIVE":
        return False

    if local_status != "ACTIVE":
        return False

    expected = expected_local_role(
        external_user_id,
        external_role,
    )

    if expected is None:
        return False

    return (
        type(local_roles) is tuple
        and local_roles == (expected,)
    )
