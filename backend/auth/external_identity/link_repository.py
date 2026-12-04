"""GETMAN external identity lookup candidate."""

from sqlalchemy import text
from .identity_link_candidate import IdentityLink

MAX_ID = (1 << 64) - 1

LINK_SQL = """
SELECT
    e.user_id AS local_user_id,
    e.external_user_id,
    e.identity_source,
    e.external_role,
    e.status AS link_status,
    u.status AS local_status,
    r.authorization_revision
FROM auth_external_identities e
JOIN users u ON u.id=e.user_id
JOIN auth_user_revisions r ON r.user_id=u.id
WHERE e.identity_source=:source
AND e.external_user_id=:external_id
"""

ROLE_SQL = """
SELECT r.code
FROM user_roles ur
JOIN roles r ON r.id=ur.role_id
WHERE ur.user_id=:uid
"""

SOURCE_SQL = """
SELECT identity_source
FROM auth_external_identities
WHERE user_id=:uid
"""


def valid_id(value):
    return type(value) is int and 1 <= value <= MAX_ID


def lookup_external_link(
    db, *,
    identity_source,
    external_user_id
):
    if identity_source != "DATA_LOGGER":
        return None

    if not valid_id(external_user_id):
        return None

    rows = db.execute(
        text(LINK_SQL),
        {
            "source": identity_source,
            "external_id": external_user_id,
        }
    ).mappings().all()

    if len(rows) != 1:
        return None

    row = rows[0]

    if row["identity_source"] != identity_source:
        return None

    if row["external_user_id"] != external_user_id:
        return None

    uid = row["local_user_id"]

    if not valid_id(uid):
        return None

    roles = db.execute(
        text(ROLE_SQL),
        {"uid": uid}
    ).scalars().all()

    return IdentityLink(
        local_user_id=uid,
        external_user_id=row["external_user_id"],
        identity_source=row["identity_source"],
        external_role=row["external_role"],
        link_status=row["link_status"],
        local_status=row["local_status"],
        local_roles=tuple(roles),
        authorization_revision=row["authorization_revision"],
    )


def local_authentication_allowed(db, user_id):

    if not valid_id(user_id):
        return False

    rows = db.execute(
        text(SOURCE_SQL),
        {"uid": user_id}
    ).scalars().all()

    # Even disabled external mappings prohibit local login.
    return len(rows) == 0
