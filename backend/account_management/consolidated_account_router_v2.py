"""Consolidated account management registration."""

from fastapi import APIRouter

from .legacy_read_router_v2 import (
    build_legacy_read_router,
)

from .account_runtime_registration_v2 import (
    build_runtime_account_router_v2,
)

from .lifecycle_runtime_registration_v2 import (
    build_runtime_lifecycle_router_v2,
)


def build_consolidated_account_router_v2(
    *,
    legacy_routers,
    creation_connection_factory,
    lifecycle_connection_factory,
):

    if not callable(creation_connection_factory):
        raise TypeError("Invalid creation connection factory")

    if not callable(lifecycle_connection_factory):
        raise TypeError("Invalid lifecycle connection factory")

    if not isinstance(legacy_routers, (tuple, list)):
        raise TypeError("Invalid legacy router collection")

    result = APIRouter()

    for legacy_router in legacy_routers:

        result.include_router(
            build_legacy_read_router(legacy_router)
        )

    result.include_router(
        build_runtime_account_router_v2(
            connection_factory=creation_connection_factory,
        )
    )

    result.include_router(
        build_runtime_lifecycle_router_v2(
            connection_factory=lifecycle_connection_factory,
        )
    )

    return result
