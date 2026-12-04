"""
Private runtime registration candidate.

Not registered in the running GETMAN application.
"""


def build_runtime_account_router():
    from backend.api.transaction_principal import (
        transaction_principal,
    )

    from backend.database_transaction import (
        development_connection,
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

    from .account_source_bridge import (
        build_source_authorizer,
    )

    from .account_management_router import (
        build_account_management_router,
    )

    source_authorizer = build_source_authorizer(
        parse_binding=parse_session_binding,
        authorize_bound_session=authorize_bound_session,
    )

    return build_account_management_router(
        connection_factory=development_connection,
        verified_principal_dependency=transaction_principal,
        source_authorizer=source_authorizer,
        password_hasher=hash_password,
    )
