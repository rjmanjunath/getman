"""Isolated GETMAN restricted writer connection."""

import os
import sys
from pathlib import Path

import pymysql

PROJECT = Path("/home/lifemedlink/getman")

sys.path.insert(0,str(PROJECT))

from backend.database_transaction import (
    DevelopmentConnection,
)

DATABASE = "getman_local45_atomic"

USERNAME = "getman_local45_writer"

SERVER_UUID = "45a521e1-efd8-11f1-a8ef-00155da9fe2a"

PASSWORD_FILE = Path(
    "/home/lifemedlink/.config/getman-local/"
    "local45-writer.password"
)


def raw_connection():

    if os.environ.get("WSL_DISTRO_NAME") != "GETMAN-Ubuntu":

        raise RuntimeError(
            "Local GETMAN WSL required"
        )

    if PASSWORD_FILE.stat().st_mode & 0o077:

        raise RuntimeError(
            "Unsafe credential permissions"
        )

    conn = pymysql.connect(
        unix_socket="/var/run/mysqld/mysqld.sock",
        user=USERNAME,
        password=PASSWORD_FILE.read_text().strip(),
        database=DATABASE,
        autocommit=False,
        charset="utf8mb4",
    )

    try:

        with conn.cursor() as cursor:

            cursor.execute("""
                SELECT DATABASE(),
                       CURRENT_USER(),
                       @@server_uuid
            """)

            expected = (
                DATABASE,
                USERNAME+"@localhost",
                SERVER_UUID,
            )

            if cursor.fetchone() != expected:

                raise RuntimeError(
                    "Unexpected database identity"
                )

        conn.rollback()

        return conn

    except BaseException:

        conn.close()
        raise


def factory():

    return DevelopmentConnection(
        raw_connection()
    )
