from datetime import datetime, timezone
from types import SimpleNamespace

from .trusted_super_admin_guard import (
    require_trusted_super_admin,
    TrustedAuthorizationDenied,
)

from .account_operation import (
    create_account_in_transaction,
)


ALLOWED_TARGETS = frozenset({
    "ADMIN",
    "SUBADMIN",
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})


def secure_create_account(
    connection,
    verified_principal,
    target_role,
    validated_data,
    password_hash,
    locked_authorization_loader,
):
    """
    Internal service candidate only.

    The connection must be dedicated to this operation.
    The principal must originate from verified authentication.
    The loader must acquire and retain authorization locks
    on this same transaction until commit or rollback.

    Neither principal nor loader may be supplied by HTTP clients.
    """

    if target_role not in ALLOWED_TARGETS:
        raise TrustedAuthorizationDenied(
            "Account type not permitted"
        )

    connection.begin()

    try:
        with connection.cursor() as cursor:
            state, source_authorized = (
                locked_authorization_loader(
                    cursor,verified_principal
                )
            )

            actor_id = require_trusted_super_admin(
                verified_principal,
                state,
                source_authorized,
                datetime.now(timezone.utc),
            )

            actor = SimpleNamespace(
                user_id=actor_id,
                role="SUPER_ADMIN",
                account_status="ACTIVE",
            )

            result = create_account_in_transaction(
                cursor,
                actor,
                target_role,
                validated_data,
                password_hash,
            )

        connection.commit()

        return result

    except BaseException:
        connection.rollback()
        raise
