import re

ROLES = frozenset({
    "ADMIN",
    "SUBADMIN",
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
})

COMMON = {
    "username",
    "email",
    "full_name",
    "phone",
    "password",
    "confirm_password",
}

class AccountInputError(ValueError):
    pass

def field(data,key,maximum,required=True):
    value=data.get(key,"")

    if not isinstance(value,str):
        raise AccountInputError("Invalid "+key)

    value=value.strip()

    if len(value)>maximum or (required and not value):
        raise AccountInputError("Invalid "+key)

    if any(ord(c)<32 or ord(c)==127 for c in value):
        raise AccountInputError("Invalid "+key)

    return value

def validate_creation_input(role,data):
    if role not in ROLES or not isinstance(data,dict):
        raise AccountInputError("Invalid account type")

    allowed=set(COMMON)

    if role=="VENDOR":
        allowed.update({
            "business_name",
            "registration_number",
        })

    if role in ("DRIVER","TECHNICIAN"):
        allowed.add("vendor_id")

    if set(data)-allowed:
        raise AccountInputError("Unexpected account field")

    result={
        "username":field(data,"username",100),
        "email":field(data,"email",255),
        "full_name":field(data,"full_name",200),
        "phone":field(data,"phone",30,False) or None,
    }

    if not re.fullmatch(
        r"[A-Za-z0-9_.@-]{3,100}",
        result["username"],
    ):
        raise AccountInputError("Invalid username")

    if not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+",
        result["email"],
    ):
        raise AccountInputError("Invalid email")

    if result["phone"] and not re.fullmatch(
        r"\+?[0-9]{7,15}",
        result["phone"],
    ):
        raise AccountInputError("Invalid phone")

    password=data.get("password")
    confirmation=data.get("confirm_password")

    if (
        not isinstance(password,str)
        or not isinstance(confirmation,str)
        or password!=confirmation
        or len(password)<12
        or not password.strip()
        or "\x00" in password
    ):
        raise AccountInputError("Invalid password")

    try:
        length=len(password.encode("utf-8"))
    except UnicodeError:
        raise AccountInputError("Invalid password") from None

    if length>72:
        raise AccountInputError("Invalid password length")

    if role=="VENDOR":
        result["business_name"]=field(
            data,"business_name",255
        )

        result["registration_number"]=field(
            data,"registration_number",100,False
        ) or None

    if role in ("DRIVER","TECHNICIAN"):
        vendor=data.get("vendor_id")

        if type(vendor) is not int or not 1<=vendor<(1<<64):
            raise AccountInputError("Invalid vendor")

        result["vendor_id"]=vendor

    return result,password
