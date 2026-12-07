"""Restricted GETMAN local authentication database."""

import os
import re
import stat

from pathlib import Path
from functools import lru_cache

import pymysql

from sqlalchemy import create_engine, event

from backend.config import get_settings
from backend.database_local import require_local_environment


DATABASE = "getman_local45_atomic"
USERNAME = "getman_local46_auth"
SERVER_UUID = "45a521e1-efd8-11f1-a8ef-00155da9fe2a"
SOCKET = "/var/run/mysqld/mysqld.sock"


def require_environment():

    require_local_environment()

    if get_settings().app_env != "development":
        raise RuntimeError(
            "Local authentication engine unavailable"
        )

    if os.environ.get("WSL_DISTRO_NAME") != "GETMAN-Ubuntu":
        raise RuntimeError("Local WSL required")

    if os.geteuid() == 0:
        raise RuntimeError(
            "Privileged runtime prohibited"
        )


def read_password():

    path = (
        Path.home()
        /".config/getman-local/local46-auth.password"
    )

    fd = os.open(
        path,
        os.O_RDONLY | os.O_NOFOLLOW
    )

    with os.fdopen(fd,"r") as file:

        info = os.fstat(file.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("Invalid credential file")

        if info.st_uid != os.getuid():
            raise RuntimeError("Invalid credential owner")

        if stat.S_IMODE(info.st_mode) != 0o600:
            raise RuntimeError("Invalid credential permissions")

        value = file.read(128).strip()

    if not re.fullmatch(r"[0-9a-f]{64}",value):
        raise RuntimeError("Invalid credential format")

    return value


def verify_identity(connection):

    require_environment()

    with connection.cursor() as cursor:

        cursor.execute("""
            SELECT DATABASE(),
                   CURRENT_USER(),
                   @@server_uuid,
                   @@foreign_key_checks
        """)

        actual = cursor.fetchone()

    expected = (
        DATABASE,
        USERNAME+"@localhost",
        SERVER_UUID,
        1
    )

    if actual != expected:
        raise RuntimeError(
            "Authentication database identity mismatch"
        )


def raw_connection():

    require_environment()

    connection = pymysql.connect(
        unix_socket=SOCKET,
        user=USERNAME,
        password=read_password(),
        database=DATABASE,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=5,
        read_timeout=10,
        write_timeout=10
    )

    try:

        verify_identity(connection)
        connection.rollback()

        return connection

    except BaseException:

        connection.close()
        raise


@lru_cache(maxsize=1)
def authentication_engine():

    require_environment()

    engine = create_engine(
        "mysql+pymysql://",
        creator=raw_connection,
        pool_size=2,
        max_overflow=2,
        pool_timeout=5,
        pool_recycle=300,
        pool_pre_ping=True,
        pool_reset_on_return="rollback",
        isolation_level="READ COMMITTED",
        hide_parameters=True
    )

    @event.listens_for(engine,"checkout")
    def verify_checkout(connection,record,proxy):

        verify_identity(connection)
        connection.rollback()

    return engine
