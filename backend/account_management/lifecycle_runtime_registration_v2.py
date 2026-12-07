"""Explicit lifecycle runtime registration."""

from backend.api.transaction_principal import transaction_principal
from backend.auth.session_binding import parse_session_binding
from backend.auth.session_source_runtime import authorize_bound_session
from backend.account_management.account_source_bridge_v2 import build_account_source_authorizer

from .lifecycle_router_v2 import (
    build_lifecycle_router_v2,
)


def build_runtime_lifecycle_router_v2(
    *,
    connection_factory,
):

    if not callable(connection_factory):

        raise TypeError(
            "Explicit lifecycle connection required"
        )

    source_authorizer = build_account_source_authorizer(
        parse_binding=parse_session_binding,
        authorize_bound_session=authorize_bound_session,
    )

    return build_lifecycle_router_v2(
        connection_factory=connection_factory,
        verified_principal_dependency=transaction_principal,
        source_authorizer=source_authorizer,
    )
