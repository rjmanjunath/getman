"""Restricted local GETMAN account lifecycle connection."""

from pathlib import Path
import os
import re
import stat

import pymysql

from backend.database_transaction import (
    DevelopmentConnection,
)


EXPECTED_IDENTITY = (
    "getman_local45_atomic",
    "getman_local46_lifecycle@localhost",
    "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
)


def raw_connection():

    if os.environ.get("WSL_DISTRO_NAME") != "GETMAN-Ubuntu":

        raise RuntimeError("Local WSL required")

    if os.getuid() == 0:

        raise RuntimeError("Unprivileged runtime required")

    path = (
        Path.home() /
        ".config/getman-local/local46-lifecycle.password"
    )

    fd = os.open(
        path,
        os.O_RDONLY | os.O_NOFOLLOW,
    )

    with os.fdopen(fd,"r") as handle:

        metadata = os.fstat(handle.fileno())

        if not (
            stat.S_ISREG(metadata.st_mode)
            and stat.S_IMODE(metadata.st_mode) == 0o600
            and metadata.st_uid == os.getuid()
        ):

            raise RuntimeError(
                "Unsafe credential file"
            )

        password = handle.read(128).strip()

    if not re.fullmatch(r"[0-9a-f]{64}",password):

        raise RuntimeError(
            "Invalid credential format"
        )

    raw = pymysql.connect(
        unix_socket="/var/run/mysqld/mysqld.sock",
        user="getman_local46_lifecycle",
        password=password,
        database="getman_local45_atomic",
        autocommit=False,
        connect_timeout=5,
        read_timeout=15,
        write_timeout=15,
        charset="utf8mb4",
    )

    try:

        with raw.cursor() as cursor:

            cursor.execute("""
                SELECT DATABASE(),
                       CURRENT_USER(),
                       @@server_uuid
            """)

            if cursor.fetchone() != EXPECTED_IDENTITY:

                raise RuntimeError(
                    "Unexpected database identity"
                )

            cursor.execute("""
                SELECT @@session.foreign_key_checks
            """)

            if cursor.fetchone() != (1,):

                raise RuntimeError(
                    "Foreign key checks disabled"
                )

        raw.rollback()

        return raw

    except BaseException:

        raw.close()

        raise


def lifecycle_connection_factory():

    return DevelopmentConnection(
        raw_connection()
    )
