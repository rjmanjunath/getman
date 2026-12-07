from .trusted_super_admin_guard import (
    LockedAuthorizationState,
    VerifiedSession,
    TrustedAuthorizationDenied,
    valid_positive_integer,
)


def required_row(cursor, sql, params):
    cursor.execute(sql, params)
    row = cursor.fetchone()

    if row is None:
        raise TrustedAuthorizationDenied(
            "Authorization record unavailable"
        )

    return row


def load_locked_account_session(cursor, principal):
    if not isinstance(principal, VerifiedSession):
        raise TrustedAuthorizationDenied(
            "Verified principal required"
        )

    uid = principal.user_id

    if not valid_positive_integer(uid):
        raise TrustedAuthorizationDenied(
            "Invalid actor identity"
        )

    if (
        principal.role not in ("SUPER_ADMIN", "ADMIN", "SUBADMIN", "VENDOR")
        or type(principal.session_id) is not str
        or not 1 <= len(principal.session_id) <= 128
    ):
        raise TrustedAuthorizationDenied(
            "Invalid session authority"
        )

    lock = required_row(
        cursor,
        """
        SELECT user_id FROM auth_user_locks
        WHERE user_id=%s FOR UPDATE
        """,
        (uid,),
    )

    if lock != (uid,):
        raise TrustedAuthorizationDenied(
            "Authorization lock unavailable"
        )

    account = required_row(
        cursor,
        """
        SELECT status,deleted_at
        FROM users WHERE id=%s FOR UPDATE
        """,
        (uid,),
    )

    revision = required_row(
        cursor,
        """
        SELECT authorization_revision
        FROM auth_user_revisions
        WHERE user_id=%s FOR UPDATE
        """,
        (uid,),
    )[0]

    cursor.execute(
        """
        SELECT r.code
        FROM user_roles ur
        JOIN roles r ON r.id=ur.role_id
        WHERE ur.user_id=%s
        ORDER BY r.code FOR SHARE
        """,
        (uid,),
    )

    roles = tuple(row[0] for row in cursor.fetchall())

    session = required_row(
        cursor,
        """
        SELECT user_id,session_id,
               authorization_revision,
               issued_at,last_activity_at,
               expires_at,revoked_at,
               identity_source,
               external_user_id,external_role
        FROM auth_sessions
        WHERE user_id=%s AND session_id=%s
        FOR UPDATE
        """,
        (uid,principal.session_id),
    )

    state = LockedAuthorizationState(
        user_id=uid,
        roles=roles,
        account_status=account[0],
        deleted_at=account[1],
        authorization_revision=revision,
        session_user_id=session[0],
        session_id=session[1],
        session_revision=session[2],
        issued_at=session[3],
        last_activity_at=session[4],
        expires_at=session[5],
        revoked_at=session[6],
        identity_source=session[7],
    )

    binding = {
        "identity_source":session[7],
        "external_user_id":session[8],
        "external_role":session[9],
    }

    return state,binding
