"""Credential-safe validation response candidate."""

from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse


class SafeLoginRoute(APIRoute):

    def get_route_handler(self):

        original = super().get_route_handler()

        async def safe_handler(request):

            try:
                return await original(request)

            except RequestValidationError:

                return JSONResponse(
                    status_code=422,
                    content={
                        "detail":"Invalid login request"
                    },
                    headers={
                        "Cache-Control":"no-store"
                    },
                )

        return safe_handler
