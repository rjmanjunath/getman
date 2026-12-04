CREATABLE_ROLES = frozenset({
    "ADMIN",
    "SUBADMIN",
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})


class AccountManagementDenied(Exception):
    pass


def require_super_admin(principal):
    role = getattr(principal, "role", None)
    status = getattr(principal, "account_status", None)

    role = getattr(role, "value", role)
    status = getattr(status, "value", status)

    if role != "SUPER_ADMIN":
        raise AccountManagementDenied("Role denied")

    if status != "ACTIVE":
        raise AccountManagementDenied("Account inactive")

    return principal


def authorize_creation(principal, target_role):
    require_super_admin(principal)

    if target_role not in CREATABLE_ROLES:
        raise AccountManagementDenied("Target role denied")

    return target_role
