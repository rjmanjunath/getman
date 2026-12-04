from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Query,
    Response,
)

from pymysql.err import IntegrityError

from .final_account_input import (
    ROLES,
    validate_creation_input,
    AccountInputError,
)

from .account_monitor import monitor_parameters

from .runtime_account_service import (
    create_authorized_account,
)

from .account_monitor_service import (
    monitor_authorized_accounts,
    monitor_authorized_vendors,
)

from .transaction_token_authority import (
    bind_verified_transaction_claims,
)

from .trusted_super_admin_guard import (
    TrustedAuthorizationDenied,
)

from .account_transaction import CommitOutcomeUnknown

def build_account_management_router(
    *,
    connection_factory,
    verified_principal_dependency,
    source_authorizer,
    password_hasher,
):
    dependencies = (
        connection_factory,
        verified_principal_dependency,
        source_authorizer,
        password_hasher,
    )

    if not all(callable(x) for x in dependencies):
        raise RuntimeError(
            "Trusted application dependencies required"
        )

    router = APIRouter(
        prefix="/api/super-admin/accounts",
        tags=["Super Admin Accounts"],
    )

    def execute(action):
        try:
            return action()

        except HTTPException:
            raise

        except PermissionError:
            raise HTTPException(
                403, "Super Admin authorization denied"
            ) from None

        except AccountInputError:
            raise HTTPException(
                422, "Invalid account information"
            ) from None

        except IntegrityError:
            raise HTTPException(
                409, "Account conflicts with existing data"
            ) from None

        except CommitOutcomeUnknown:
            raise HTTPException(
                503,
                "Account outcome requires verification. "
                "Do not retry automatically.",
            ) from None

        except ValueError:
            raise HTTPException(
                422, "Invalid account operation"
            ) from None

        except Exception:
            raise HTTPException(
                500, "Account operation unavailable"
            ) from None

    def check_role(role):
        if role not in ROLES:
            raise HTTPException(
                404, "Account type unavailable"
            )

    @router.get("/vendor-options")
    def vendor_options(
        response: Response,
        claims=Depends(verified_principal_dependency),
    ):
        response.headers["Cache-Control"] = "no-store"

        return execute(
            lambda: monitor_authorized_vendors(
                connection_factory,
                claims,
                source_authorizer,
            )
        )

    @router.get("/{role}")
    def monitor(
        role: str,
        response: Response,
        search: str = Query("", max_length=100),
        status: str = Query("", max_length=20),
        page: int = Query(1, ge=1, le=10000),
        claims=Depends(verified_principal_dependency),
    ):
        response.headers["Cache-Control"] = "no-store"

        def operation():
            bind_verified_transaction_claims(claims)
            check_role(role)

            monitor_parameters(
                role, search, status, page
            )

            return monitor_authorized_accounts(
                connection_factory,
                claims,
                source_authorizer,
                role,
                search,
                status,
                page,
            )

        return execute(operation)

    @router.post("/{role}", status_code=201)
    def create(
        role: str,
        response: Response,
        payload: dict = Body(...),
        claims=Depends(verified_principal_dependency),
    ):
        response.headers["Cache-Control"] = "no-store"

        def operation():
            bind_verified_transaction_claims(claims)
            check_role(role)

            data, password = validate_creation_input(
                role, payload
            )

            password_hash = password_hasher(password)

            result = create_authorized_account(
                connection_factory,
                claims,
                role,
                data,
                password_hash,
                source_authorizer,
            )

            allowed = {
                "user_id",
                "role",
                "status",
                "vendor_id",
                "worker_id",
            }

            output = {
                key: value
                for key, value in result.items()
                if key in allowed
            }

            for key in (
                "user_id", "vendor_id", "worker_id"
            ):
                if key in output:
                    output[key] = str(output[key])

            return output

        return execute(operation)


    from fastapi import Depends as ApprovalDepends
    from fastapi.responses import JSONResponse
    from .account_approval import (
        approve_authorized_account,
    )
    from .account_transaction import CommitOutcomeUnknown

    @router.post("/{role}/{user_id}/approve")
    def approve_account(
        role: str,
        user_id: int,
        claims=ApprovalDepends(
            verified_principal_dependency
        ),
    ):
        headers = {"Cache-Control": "no-store"}

        try:
            result = approve_authorized_account(
                connection_factory,
                claims,
                source_authorizer,
                role,
                user_id,
            )
        except PermissionError:
            return JSONResponse(
                status_code=403,
                content={"detail": "Access denied"},
                headers=headers,
            )
        except ValueError:
            return JSONResponse(
                status_code=422,
                content={
                    "detail":
                    "Account is not eligible for approval"
                },
                headers=headers,
            )
        except CommitOutcomeUnknown:
            return JSONResponse(
                status_code=503,
                content={
                    "detail":
                    "Approval outcome unknown. "
                    "Refresh monitoring before retrying."
                },
                headers=headers,
            )
        except Exception:
            return JSONResponse(
                status_code=500,
                content={"detail": "Approval failed"},
                headers=headers,
            )

        return JSONResponse(
            status_code=200,
            content=result,
            headers=headers,
        )

    return router
