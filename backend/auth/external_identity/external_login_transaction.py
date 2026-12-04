'External login transaction. Offline candidate.'
from backend.auth.session_binding import SessionBinding
from .authentication_adapter import ExternalAuthentication
from .identity_role_policy import expected_local_role
from .identity_link_candidate import IdentityLink
from .link_repository import lookup_external_link, valid_id
from backend.auth.auth_user_lock import acquire_user_lock
from backend.auth.session_issuance import issue_authenticated_session

def valid_external_authentication(auth):
    return (
        type(auth) is ExternalAuthentication
        and auth.identity_source == "DATA_LOGGER"
        and auth.role in ("ADMIN", "SUBADMIN")
        and valid_id(auth.local_user_id)
        and valid_id(auth.external_user_id)
        and expected_local_role(auth.external_user_id, auth.role) is not None
        and valid_id(auth.authorization_revision)
    )

def matching_locked_link(auth, link):
    return valid_external_authentication(auth) and type(link) is IdentityLink and valid_id(link.local_user_id) and valid_id(link.external_user_id) and valid_id(link.authorization_revision) and (link.local_user_id == auth.local_user_id) and (link.external_user_id == auth.external_user_id) and (link.identity_source == 'DATA_LOGGER') and (link.external_role == auth.role) and (link.local_roles == (expected_local_role(auth.external_user_id, auth.role),)) and (link.link_status == 'ACTIVE') and (link.local_status == 'ACTIVE') and (link.authorization_revision == auth.authorization_revision)

def issue_external_session(conn, auth):
    if conn.in_transaction() is not True:
        raise RuntimeError('Active transaction required')
    if not valid_external_authentication(auth):
        return None
    uid = auth.local_user_id
    if auth.role not in ('ADMIN', 'SUBADMIN'):
        return None
    acquire_user_lock(conn, uid)
    link = lookup_external_link(conn, identity_source='DATA_LOGGER', external_user_id=auth.external_user_id)
    if not matching_locked_link(auth, link):
        return None
    return issue_authenticated_session(conn, uid=uid, revision=auth.authorization_revision, binding=SessionBinding('DATA_LOGGER', auth.external_user_id, auth.role))
