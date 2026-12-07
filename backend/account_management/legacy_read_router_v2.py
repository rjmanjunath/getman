"""Preserve legacy read endpoints without legacy mutation handlers."""

from fastapi import APIRouter
from fastapi.routing import APIRoute


READ_METHODS = frozenset({
    "GET",
    "HEAD",
    "OPTIONS",
})


def build_legacy_read_router(source_router):

    if not isinstance(source_router, APIRouter):
        raise TypeError("Invalid legacy router")

    result = APIRouter()

    for route in source_router.routes:

        if not isinstance(route, APIRoute):
            raise ValueError("Unsupported legacy route")

        methods = frozenset(route.methods or ())

        if not methods:
            raise ValueError("Missing route methods")

        if methods <= READ_METHODS:

            result.routes.append(route)

        elif methods & READ_METHODS:

            raise ValueError(
                "Mixed read/write route requires explicit migration"
            )

    return result
