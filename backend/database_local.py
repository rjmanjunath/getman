"""Isolated GETMAN local development database adapter."""

import os
import stat
from pathlib import Path

import pymysql

from sqlalchemy import create_engine, event

from backend.config import get_settings


LOCAL_IDENTITY = (
    "getman",
    "getman_local_app@127.0.0.1",
    "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
)


def require_local_environment():
    settings = get_settings()

    if settings.app_env != "development":
        raise RuntimeError("Development environment required")

    if os.environ.get("WSL_DISTRO_NAME") != "GETMAN-Ubuntu":
        raise RuntimeError("Unauthorized local environment")

    if settings.external_auth_enabled:
        raise RuntimeError("External authentication forbidden locally")


def read_local_password():
    path = (
        Path.home()
        / ".config/getman-local/mysql.password"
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
        raise RuntimeError("Invalid local credential")

    return password


def verify_local_identity(connection):
    with connection.cursor() as cur:
        cur.execute(
            "SELECT DATABASE(), CURRENT_USER(), @@server_uuid"
        )

        if cur.fetchone() != LOCAL_IDENTITY:
            raise RuntimeError("Local database identity mismatch")

        cur.execute(
            "SET SESSION innodb_lock_wait_timeout=5"
        )


def local_connection():
    require_local_environment()

    connection = pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user="getman_local_app",
        password=read_local_password(),
        database="getman",
        charset="utf8mb4",
        autocommit=True,
        local_infile=False,
        connect_timeout=5,
        read_timeout=15,
        write_timeout=15,
    )

    try:
        verify_local_identity(connection)
        return connection

    except BaseException:
        connection.close()
        raise


def create_local_engine():
    require_local_environment()

    engine = create_engine(
        "mysql+pymysql://",
        creator=local_connection,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=0,
        pool_timeout=10,
        pool_recycle=1800,
        isolation_level="READ COMMITTED",
        hide_parameters=True,
    )

    @event.listens_for(engine, "checkout")
    def verify_checkout(connection, record, proxy):
        try:
            verify_local_identity(connection)
        except BaseException:
            record.invalidate()
            raise

    return engine
