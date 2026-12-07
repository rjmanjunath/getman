"""Deterministic account authorization lock ordering."""

from .account_approval_policy_v2 import valid_id


def ordered_account_ids(*user_ids):

    if not user_ids:

        raise ValueError("Account identities required")

    if not all(valid_id(uid) for uid in user_ids):

        raise ValueError("Invalid account identity")

    return tuple(sorted(set(user_ids)))


def lock_account_identities(cursor,*user_ids):

    identities = ordered_account_ids(*user_ids)

    for uid in identities:

        cursor.execute(
            """
            SELECT user_id
            FROM auth_user_locks
            WHERE user_id=%s
            FOR UPDATE
            """,
            (uid,),
        )

        rows = cursor.fetchall()

        if tuple(rows) != ((uid,),):

            raise PermissionError(
                "Account authorization lock unavailable"
            )

    return identities
