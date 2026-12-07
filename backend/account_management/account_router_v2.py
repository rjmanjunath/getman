"""Versioned role-aware account creation API."""

import logging

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Response,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from pymysql.err import IntegrityError

from .account_transaction import CommitOutcomeUnknown

from .account_application_v2 import (
    create_account_application_v2,
)

from .account_input_v2 import (
    validate_account_input_v2,
)

from .account_response_v2 import ROLES

logger = logging.getLogger(__name__)


class AccountWriteRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def safe_handler(request):
            try:
                return await handler(request)
            except RequestValidationError:
                return JSONResponse(
                    status_code=422,
                    content={"detail": "Invalid account request"},
                    headers={"Cache-Control": "no-store"},
                )

        return safe_handler


def build_account_router_v2(
    *,
    connection_factory,
    verified_principal_dependency,
    password_hasher,
    source_authorizer,
):

    router = APIRouter(
        prefix="/api/v2/accounts",
        tags=["Account Management V2"],
        route_class=AccountWriteRoute,
    )

    @router.post("/{role}",status_code=201)
    def create_account(
        role: str,
        response: Response,
        payload: dict = Body(...),
        claims = Depends(verified_principal_dependency),
    ):

        response.headers["Cache-Control"] = "no-store"

        target_role = role.upper()

        if target_role not in ROLES:

            raise HTTPException(
                status_code=422,
                detail="Unsupported account role",
            )

        try:

            validate_account_input_v2(
                target_role,payload
            )

        except ValueError:

            raise HTTPException(
                status_code=422,
                detail="Invalid account information",
            ) from None

        try:

            return create_account_application_v2(
                connection_factory=connection_factory,
                verified_claims=claims,
                target_role=target_role,
                request_data=payload,
                password_hasher=password_hasher,
                source_authorizer=source_authorizer,
            )

        except CommitOutcomeUnknown:

            raise HTTPException(
                status_code=503,
                detail=(
                    "Account creation outcome uncertain. "
                    "Verify account status before retrying."
                ),
            ) from None

        except PermissionError:

            raise HTTPException(
                status_code=403,
                detail="Account creation not authorized",
            ) from None

        except IntegrityError as exc:

            if exc.args and exc.args[0] == 1062:

                raise HTTPException(
                    status_code=409,
                    detail="Account information already exists",
                ) from None

            logger.error(
                "Account creation integrity failure"
            )

            raise HTTPException(
                status_code=500,
                detail="Account creation failed",
            ) from None

        except Exception:

            logger.error(
                "Account creation operation failed"
            )

            raise HTTPException(
                status_code=500,
                detail="Account creation failed",
            ) from None

    return router
