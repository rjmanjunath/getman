"""Authenticated account lifecycle HTTP endpoints."""

import logging
import re

import pymysql

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Response,
)

from .runtime_approval_service_v2 import (
    approve_authorized_account_v2,
)

from .runtime_rejection_service_v2 import (
    reject_authorized_account_v2,
)

from .runtime_resubmission_service_v2 import (
    resubmit_authorized_account_v2,
)

from .account_transaction import CommitOutcomeUnknown
from .account_router_v2 import AccountWriteRoute
from .account_status_v2 import StatusConflict, change_account_status
from .creation_policy_v2 import ACCOUNT_ROLES


logger = logging.getLogger(__name__)

TARGET_ROLES = frozenset({
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})

MAX_ID = 18446744073709551615


def validate_target(role,user_id,roles=TARGET_ROLES):

    role = role.upper()

    if role not in roles:

        raise HTTPException(
            status_code=422,
            detail="Unsupported account role",
        )

    if not re.fullmatch(
        r"[1-9][0-9]{0,19}",user_id
    ):

        raise HTTPException(
            status_code=422,
            detail="Invalid account identifier",
        )

    uid = int(user_id)

    if uid > MAX_ID:

        raise HTTPException(
            status_code=422,
            detail="Invalid account identifier",
        )

    return role,uid


def execute_http_operation(operation,**kwargs):

    try:

        return operation(**kwargs)

    except CommitOutcomeUnknown:

        raise HTTPException(
            status_code=503,
            detail=(
                "Operation outcome uncertain. "
                "Verify account status before retrying."
            ),
        ) from None

    except PermissionError:

        raise HTTPException(
            status_code=403,
            detail="Account operation not authorized",
        ) from None

    except StatusConflict as exc:
        raise HTTPException(409, str(exc)) from None

    except ValueError:

        raise HTTPException(
            status_code=422,
            detail="Invalid account operation",
        ) from None

    except pymysql.err.IntegrityError as exc:

        if exc.args[0] == 1062:

            raise HTTPException(
                status_code=409,
                detail="Account information conflicts",
            ) from None

        logger.error("Lifecycle integrity failure")

        raise HTTPException(
            status_code=500,
            detail="Account operation failed",
        ) from None

    except pymysql.err.OperationalError as exc:

        if exc.args[0] in (1205,1213):

            raise HTTPException(
                status_code=503,
                detail="Account operation temporarily unavailable",
            ) from None

        logger.error("Lifecycle database failure")

        raise HTTPException(
            status_code=500,
            detail="Account operation failed",
        ) from None

    except Exception:

        logger.error("Lifecycle operation failure")

        raise HTTPException(
            status_code=500,
            detail="Account operation failed",
        ) from None


def build_lifecycle_router_v2(
    *,
    connection_factory,
    verified_principal_dependency,
    source_authorizer,
):

    for dependency in (
        connection_factory,
        verified_principal_dependency,
        source_authorizer,
    ):

        if not callable(dependency):

            raise TypeError(
                "Lifecycle dependency required"
            )

    router = APIRouter(
        prefix="/api/v2/accounts",
        tags=["Account Lifecycle V2"],
        route_class=AccountWriteRoute,
    )

    def arguments(role,user_id,claims):

        role,uid = validate_target(
            role,user_id
        )

        return {
            "connection_factory":connection_factory,
            "verified_claims":claims,
            "target_user_id":uid,
            "target_role":role,
            "source_authorizer":source_authorizer,
        }

    @router.post("/{role}/{user_id}/approve")
    def approve(
        role:str,
        user_id:str,
        response:Response,
        claims=Depends(
            verified_principal_dependency
        ),
    ):

        result = execute_http_operation(
            approve_authorized_account_v2,
            **arguments(role,user_id,claims),
        )

        response.headers["Cache-Control"] = "no-store"

        return result

    @router.post("/{role}/{user_id}/reject")
    def reject(
        role:str,
        user_id:str,
        response:Response,
        payload:dict=Body(...),
        claims=Depends(
            verified_principal_dependency
        ),
    ):

        if set(payload) != {"reason"}:

            raise HTTPException(
                status_code=422,
                detail="Rejection reason required",
            )

        result = execute_http_operation(
            reject_authorized_account_v2,
            reason=payload["reason"],
            **arguments(role,user_id,claims),
        )

        response.headers["Cache-Control"] = "no-store"

        return result

    @router.post("/{role}/{user_id}/resubmit")
    def resubmit(
        role:str,
        user_id:str,
        response:Response,
        payload:dict=Body(...),
        claims=Depends(
            verified_principal_dependency
        ),
    ):

        result = execute_http_operation(
            resubmit_authorized_account_v2,
            request_data=payload,
            **arguments(role,user_id,claims),
        )

        response.headers["Cache-Control"] = "no-store"

        return result

    @router.post("/{role}/{user_id}/status")
    def change_status(
        role: str,
        user_id: str,
        response: Response,
        payload: dict = Body(...),
        claims=Depends(verified_principal_dependency),
    ):
        role, uid = validate_target(role, user_id, ACCOUNT_ROLES)
        version = payload.get("expected_revision")
        if (
            not {"action", "expected_revision"} <= payload.keys()
            or payload.keys() - {"action", "expected_revision", "reason"}
            or type(version) is not str
            or not re.fullmatch(r"[1-9][0-9]{0,19}", version)
        ):
            raise HTTPException(422, "Invalid status change")
        response.headers["Cache-Control"] = "no-store"
        return execute_http_operation(
            change_account_status,
            connection_factory=connection_factory,
            source_authorizer=source_authorizer,
            verified_claims=claims,
            target_user_id=uid,
            target_role=role,
            action=payload["action"],
            expected_revision=int(version),
            reason=payload.get("reason"),
        )

    return router
