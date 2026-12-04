MAX_ID = (1 << 64) - 1


def valid_id(value):
    return type(value) is int and 1 <= value <= MAX_ID


def authorize_local_subadmin(
    *,
    user_id,
    roles,
    account_status,
    deleted_at,
    revision,
    external_link_count,
):
    return (
        valid_id(user_id)
        and type(roles) is tuple
        and roles == ("SUBADMIN",)
        and account_status == "ACTIVE"
        and deleted_at is None
        and valid_id(revision)
        and type(external_link_count) is int
        and external_link_count == 0
    )
