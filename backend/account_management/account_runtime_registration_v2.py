"""Account V2 runtime registration.

Connection factory must be explicitly supplied.
No implicit production database connection.
"""

def build_runtime_account_router_v2(
    *,
    connection_factory,
):

    if not callable(connection_factory):
        raise TypeError("Connection factory required")

    from backend.api.transaction_principal import (
        transaction_principal,
    )

    from backend.auth.passwords_candidate import (
        hash_password,
    )

    from backend.auth.session_binding import (
        parse_session_binding,
    )

    from backend.auth.session_source_runtime import (
        authorize_bound_session,
    )

    from .account_source_bridge_v2 import (
        build_account_source_authorizer,
    )

    from .account_router_v2 import (
        build_account_router_v2,
    )

    source_authorizer = build_account_source_authorizer(
        parse_binding=parse_session_binding,
        authorize_bound_session=authorize_bound_session,
    )

    return build_account_router_v2(
        connection_factory=connection_factory,
        verified_principal_dependency=transaction_principal,
        password_hasher=hash_password,
        source_authorizer=source_authorizer,
    )
