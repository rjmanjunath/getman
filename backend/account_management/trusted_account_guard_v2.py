"""Role-aware account management session authority."""

from .trusted_super_admin_guard import (
    VerifiedSession,
    LockedAuthorizationState,
    TrustedAuthorizationDenied,
    valid_positive_integer,
    utc,
)

ACCOUNT_ACTOR_ROLES = frozenset({
    "SUPER_ADMIN",
    "ADMIN",
    "SUBADMIN",
    "VENDOR",
})


def require_trusted_account_actor(
    principal,
    state,
    source_authorized,
    now,
):
    if not isinstance(principal, VerifiedSession):
        raise TrustedAuthorizationDenied(
            "Verified principal required"
        )

    if not isinstance(state, LockedAuthorizationState):
        raise TrustedAuthorizationDenied(
            "Locked authorization state required"
        )

    checks = (
        valid_positive_integer(principal.user_id),
        valid_positive_integer(state.user_id),
        valid_positive_integer(state.session_user_id),

        principal.user_id == state.user_id,
        principal.user_id == state.session_user_id,

        type(principal.role) is str,
        principal.role in ACCOUNT_ACTOR_ROLES,
        state.roles == (principal.role,),

        state.account_status == "ACTIVE",
        state.deleted_at is None,

        type(principal.session_id) is str,
        1 <= len(principal.session_id) <= 128,
        principal.session_id == state.session_id,

        valid_positive_integer(
            principal.authorization_revision
        ),

        valid_positive_integer(
            state.authorization_revision
        ),

        valid_positive_integer(
            state.session_revision
        ),

        principal.authorization_revision
            == state.authorization_revision,

        principal.authorization_revision
            == state.session_revision,

        state.revoked_at is None,

        state.identity_source in (
            "LOCAL", "DATA_LOGGER"
        ),

        (
            principal.role != "VENDOR"
            or state.identity_source == "LOCAL"
        ),

        source_authorized is True,
    )

    if not all(checks):
        raise TrustedAuthorizationDenied(
            "Account management authorization denied"
        )

    now = utc(now)

    if not (
        utc(state.issued_at)
        <= utc(state.last_activity_at)
        <= now
        < utc(state.expires_at)
    ):
        raise TrustedAuthorizationDenied(
            "Session expired or invalid"
        )

    return principal.user_id
