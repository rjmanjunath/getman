"""Role-aware account creation application service."""

from .account_input_v2 import (
    validate_account_input_v2,
)

from .runtime_account_service_v2 import (
    create_authorized_account_v2,
)

from .account_response_v2 import (
    build_account_response,
)


def create_account_application_v2(
    *,
    connection_factory,
    verified_claims,
    target_role,
    request_data,
    password_hasher,
    source_authorizer,
):

    if not callable(connection_factory):
        raise TypeError("Invalid connection factory")

    if not callable(password_hasher):
        raise TypeError("Invalid password hasher")

    if not callable(source_authorizer):
        raise TypeError("Invalid source authorizer")

    validated_data,password = validate_account_input_v2(
        target_role,
        request_data,
    )

    password_hash = password_hasher(password)

    del password

    result = create_authorized_account_v2(
        connection_factory,
        verified_claims,
        target_role,
        validated_data,
        password_hash,
        source_authorizer,
    )

    return build_account_response(result)
