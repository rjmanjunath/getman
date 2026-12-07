"""Restricted GETMAN local monitoring database engine."""

import os
import re
import stat

from functools import lru_cache
from pathlib import Path

import pymysql

from sqlalchemy import create_engine, event


DATABASE = "getman_local45_atomic"

ACCOUNT = "getman_local46_monitor"

SERVER_UUID = "45a521e1-efd8-11f1-a8ef-00155da9fe2a"

SOCKET = "/var/run/mysqld/mysqld.sock"


def require_environment():

    if os.getuid() == 0:
        raise RuntimeError("Root execution prohibited")

    if os.environ.get("WSL_DISTRO_NAME") != "GETMAN-Ubuntu":
        raise RuntimeError("Unexpected development environment")

    if os.environ.get("APP_ENV") != "development":
        raise RuntimeError("Development environment required")


def read_password():

    path = (
        Path.home()
        / ".config"
        / "getman-local"
        / "local46-monitor.password"
    )

    fd = os.open(
        path,
        os.O_RDONLY | os.O_NOFOLLOW
    )

    with os.fdopen(fd, "r") as handle:

        info = os.fstat(handle.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("Invalid credential file")

        if info.st_uid != os.getuid():
            raise RuntimeError("Invalid credential owner")

        if stat.S_IMODE(info.st_mode) != 0o600:
            raise RuntimeError("Invalid credential permissions")

        password = handle.read(128).strip()

    if not re.fullmatch(r"[0-9a-f]{64}", password):
        raise RuntimeError("Invalid credential format")

    return password


def verify_identity(conn):

    with conn.cursor() as cursor:

        cursor.execute("""
            SELECT DATABASE(),
                   CURRENT_USER(),
                   @@server_uuid,
                   @@foreign_key_checks,
                   @@session.transaction_read_only
        """)

        identity = cursor.fetchone()

    expected = (
        DATABASE,
        ACCOUNT + "@localhost",
        SERVER_UUID,
        1,
        1,
    )

    if identity != expected:
        raise RuntimeError("Unexpected monitoring identity")


def raw_connection():

    require_environment()

    conn = pymysql.connect(
        unix_socket=SOCKET,
        user=ACCOUNT,
        password=read_password(),
        database=DATABASE,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=5,
        read_timeout=10,
        write_timeout=10,
    )

    try:

        with conn.cursor() as cursor:

            cursor.execute(
                "SET SESSION TRANSACTION READ ONLY"
            )

        verify_identity(conn)

        conn.rollback()

        return conn

    except BaseException:

        conn.close()

        raise


@lru_cache(maxsize=1)
def monitoring_engine():

    require_environment()

    engine = create_engine(
        "mysql+pymysql://",
        creator=raw_connection,
        pool_size=2,
        max_overflow=1,
        pool_timeout=5,
        pool_recycle=300,
        pool_pre_ping=True,
        pool_reset_on_return="rollback",
        isolation_level="READ COMMITTED",
        hide_parameters=True,
        echo=False,
    )

    @event.listens_for(engine, "checkout")
    def verify_checkout(
        dbapi_connection,
        connection_record,
        connection_proxy,
    ):

        require_environment()

        try:

            verify_identity(dbapi_connection)

            dbapi_connection.rollback()

        except BaseException:

            connection_record.invalidate()

            raise

    return engine
