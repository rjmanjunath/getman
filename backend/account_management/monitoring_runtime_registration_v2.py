"""Restricted local Super Admin monitoring registration."""

from backend.api.transaction_principal import (
    transaction_principal,
)

from backend.auth.session_binding import (
    parse_session_binding,
)

from backend.auth.session_source_runtime import (
    authorize_bound_session,
)

from backend.account_management.account_connections_v2 import (
    lifecycle_connection_factory,
)

from backend.account_management.account_source_bridge_v2 import (
    build_account_source_authorizer,
)

from backend.account_management.account_management_router import (
    build_account_management_router,
)

from backend.account_management.legacy_read_router_v2 import (
    build_legacy_read_router,
)


def reject_password_hashing(*args, **kwargs):
    raise PermissionError(
        "Monitoring registration does not permit account creation"
    )


def build_runtime_monitoring_router_v2():

    source_authorizer = build_account_source_authorizer(
        parse_binding=parse_session_binding,
        authorize_bound_session=authorize_bound_session,
    )

    router = build_account_management_router(
        connection_factory=lifecycle_connection_factory,
        verified_principal_dependency=transaction_principal,
        source_authorizer=source_authorizer,
        password_hasher=reject_password_hashing,
    )

    return build_legacy_read_router(router)
