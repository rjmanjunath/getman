def initialize_account_security(cursor, user_id):
    cursor.execute(
        """
        INSERT INTO auth_user_locks (user_id)
        VALUES (%s)
        """,
        (user_id,),
    )

    if cursor.rowcount != 1:
        raise RuntimeError("Lock initialization failed")

    cursor.execute(
        """
        INSERT INTO auth_user_revisions
        (user_id, authorization_revision)
        VALUES (%s, 1)
        """,
        (user_id,),
    )

    if cursor.rowcount != 1:
        raise RuntimeError("Revision initialization failed")
