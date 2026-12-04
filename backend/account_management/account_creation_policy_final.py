from .super_admin_policy import authorize_creation

ACCOUNT_POLICIES = {}


def creation_plan(principal, role):
    authorize_creation(principal, role)

    if role not in ACCOUNT_POLICIES:
        raise ValueError("Unsupported account type")

    return dict(ACCOUNT_POLICIES[role])


ACCOUNT_POLICIES["ADMIN"] = {
    "role": "ADMIN",
    "user_status": "ACTIVE",
    "identity_source": "LOCAL",
    "requires_vendor": False,
    "requires_approval": False,
}


ACCOUNT_POLICIES["SUBADMIN"] = {
    "role": "SUBADMIN",
    "user_status": "ACTIVE",
    "identity_source": "LOCAL",
    "requires_vendor": False,
    "requires_approval": False,
}


ACCOUNT_POLICIES["VENDOR"] = {
    "role": "VENDOR",
    "user_status": "PENDING",
    "vendor_status": "PENDING",
    "identity_source": "LOCAL",
    "requires_vendor": False,
    "requires_approval": True,
    "requires_business_name": True,
}


ACCOUNT_POLICIES["DRIVER"] = {
    "role": "DRIVER",
    "user_status": "PENDING",
    "worker_type": "DRIVER",
    "approval_status": "PENDING",
    "availability_status": "OFFLINE",
    "membership_status": "PENDING",
    "identity_source": "LOCAL",
    "requires_vendor": True,
    "required_vendor_status": "APPROVED",
    "requires_approval": True,
}


ACCOUNT_POLICIES["TECHNICIAN"] = {
    "role": "TECHNICIAN",
    "user_status": "PENDING",
    "worker_type": "TECHNICIAN",
    "approval_status": "PENDING",
    "availability_status": "OFFLINE",
    "membership_status": "PENDING",
    "identity_source": "LOCAL",
    "requires_vendor": True,
    "required_vendor_status": "APPROVED",
    "requires_approval": True,
}
