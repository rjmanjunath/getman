"""Authenticated authority for account resubmission."""

from .approval_authority_v2 import (
    bind_account_transaction_claims,
    require_unexpired_token,
    load_locked_account_session,
    require_trusted_account_actor,
    now_utc,
)


RESUBMISSION_ACTORS = frozenset({
    "SUBADMIN",
    "VENDOR",
})


def build_resubmission_authority(
    verified_claims,
    source_authorizer,
):

    if not callable(source_authorizer):

        raise TypeError(
            "Trusted source authorizer required"
        )

    authority = bind_account_transaction_claims(
        verified_claims
    )

    principal = authority.principal

    require_unexpired_token(authority)

    if principal.role not in RESUBMISSION_ACTORS:

        raise PermissionError(
            "Resubmission not authorized"
        )

    def authorize(conn):

        require_unexpired_token(authority)

        with conn.cursor() as cursor:

            state,binding = load_locked_account_session(
                cursor,
                principal,
            )

        require_trusted_account_actor(
            principal,
            state,
            True,
            now_utc(),
        )

        source_authorized = source_authorizer(
            conn,
            state,
            binding,
        )

        require_unexpired_token(authority)

        actor_user_id = require_trusted_account_actor(
            principal,
            state,
            source_authorized,
            now_utc(),
        )

        if principal.role not in RESUBMISSION_ACTORS:

            raise PermissionError(
                "Resubmission not authorized"
            )

        return actor_user_id

    return authority,authorize
