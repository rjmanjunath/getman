"""Invalidate refresh tokens during account approval."""

from .account_approval_policy_v2 import valid_id


def revoke_approval_refresh_tokens(
    cursor,
    *,
    target_user_id,
):

    if not valid_id(target_user_id):
        raise ValueError("Invalid target account")

    cursor.execute(
        """
        UPDATE auth_refresh_tokens t
        JOIN auth_sessions s
          ON s.session_id=t.session_id
        SET t.revoked_at=UTC_TIMESTAMP(6)
        WHERE s.user_id=%s
          AND t.revoked_at IS NULL
        """,
        (target_user_id,),
    )

    count = cursor.rowcount

    if type(count) is not int or count < 0:
        raise RuntimeError("Token revocation failed")

    return count
