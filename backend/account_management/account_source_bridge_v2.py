from .identity_transaction_adapter import (
    IdentityTransactionAdapter,
)

from .trusted_super_admin_guard import (
    LockedAuthorizationState,
)


def build_account_source_authorizer(
    *,
    parse_binding,
    authorize_bound_session,
):
    if not callable(parse_binding):
        raise TypeError("Binding parser required")

    if not callable(authorize_bound_session):
        raise TypeError("Identity authority required")

    def authorize(conn, state, binding):
        try:
            if not isinstance(
                state, LockedAuthorizationState
            ):
                return False

            if (
                state.roles not in (
                    ("SUPER_ADMIN",),
                    ("ADMIN",),
                    ("SUBADMIN",),
                    ("VENDOR",),
                )
                or (
                    state.roles == ("VENDOR",)
                    and state.identity_source != "LOCAL"
                )
                or state.account_status != "ACTIVE"
                or state.deleted_at is not None
            ):
                return False

            if type(binding) is not dict:
                return False

            if set(binding) != {
                "identity_source",
                "external_user_id",
                "external_role",
            }:
                return False

            if (
                binding["identity_source"]
                != state.identity_source
            ):
                return False

            parsed = parse_binding(
                binding["identity_source"],
                binding["external_user_id"],
                binding["external_role"],
            )

            if parsed is None:
                return False

            db = IdentityTransactionAdapter(conn)

            result = authorize_bound_session(
                db,
                binding=parsed,
                user_id=state.user_id,
                account_status=state.account_status,
                roles=state.roles,
                revision=state.authorization_revision,
            )

            return (
                result is True
                and conn.in_transaction is True
            )

        except Exception:
            return False

    return authorize
