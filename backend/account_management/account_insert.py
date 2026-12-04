def insert_user(cursor, data, password_hash, status):
    cursor.execute(
        """
        INSERT INTO users
        (username, email, password_hash,
         full_name, phone, status)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            data["username"],
            data["email"],
            password_hash,
            data["full_name"],
            data.get("phone"),
            status,
        ),
    )

    user_id = cursor.lastrowid

    if not user_id:
        raise RuntimeError("User insertion failed")

    return user_id


def insert_role(cursor, user_id, role):
    cursor.execute(
        """
        INSERT INTO user_roles (user_id, role_id)
        SELECT %s, id FROM roles WHERE code = %s
        """,
        (user_id, role),
    )

    if cursor.rowcount != 1:
        raise RuntimeError("Role assignment failed")
