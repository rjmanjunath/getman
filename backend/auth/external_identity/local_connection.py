"""Isolated development-only external identity connection."""

import os
import stat
from pathlib import Path

import pymysql
from pymysql.cursors import DictCursor

from backend.database_local import require_local_environment


EXPECTED_IDENTITY = {
    "DATABASE()": "getman_local_auth",
    "CURRENT_USER()":
        "getman_local_external_reader@127.0.0.1",
    "@@server_uuid":
        "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
}


def read_password():
    path = (
        Path.home()
        / ".config/getman-local/external-reader.password"
    )

    fd = os.open(
        path,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
    )

    with os.fdopen(fd, "r") as stream:
        info = os.fstat(stream.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("Invalid credential file")

        if info.st_uid != os.getuid():
            raise RuntimeError("Invalid credential owner")

        if stat.S_IMODE(info.st_mode) != 0o600:
            raise RuntimeError("Invalid credential permissions")

        password = stream.read(257).strip()

    if not 0 < len(password) <= 256:
        raise RuntimeError("Invalid credential")

    return password


def open_local_external_connection():
    require_local_environment()

    conn = pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user="getman_local_external_reader",
        password=read_password(),
        database="getman_local_auth",
        cursorclass=DictCursor,
        charset="utf8mb4",
        autocommit=False,
        local_infile=False,
        connect_timeout=5,
        read_timeout=10,
        write_timeout=10,
    )

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DATABASE(), CURRENT_USER(), @@server_uuid"
            )

            if cur.fetchone() != EXPECTED_IDENTITY:
                raise RuntimeError(
                    "Local authentication identity mismatch"
                )

            cur.execute("START TRANSACTION READ ONLY")

        return conn

    except BaseException:
        conn.close()
        raise
