import os
import stat
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.pool import QueuePool
import pymysql


def validate_socket(socket_path):
    path = Path(socket_path)

    if not path.is_absolute():
        raise RuntimeError("Absolute socket path required")

    if path.is_symlink():
        raise RuntimeError("Socket symlink rejected")

    resolved = path.resolve(strict=True)

    if resolved != path:
        raise RuntimeError("Indirect socket path rejected")

    parent = resolved.parent

    if parent.parent != Path("/var/tmp"):
        raise RuntimeError("Private workspace required")

    if not parent.name.startswith("getman-recovery."):
        raise RuntimeError("Unauthorized workspace")

    info = parent.stat()

    if info.st_uid != os.getuid():
        raise RuntimeError("Workspace owner mismatch")

    if info.st_mode & 0o077:
        raise RuntimeError("Workspace permissions unsafe")

    socket_info = resolved.stat()

    if not stat.S_ISSOCK(socket_info.st_mode):
        raise RuntimeError("Unix socket required")

    if socket_info.st_uid != os.getuid():
        raise RuntimeError("Socket owner mismatch")

    return str(resolved)


def verify_identity(connection, socket_path, username):
    with connection.cursor() as cur:
        cur.execute(
            "SELECT DATABASE(), CURRENT_USER(), "
            "@@skip_networking, @@port, @@socket, "
            "@@datadir, @@local_infile"
        )

        row = cur.fetchone()

        expected_data = str(
            Path(socket_path).parent / "data"
        )

        if (
            row[0] != "getman"
            or row[1] != username + "@localhost"
            or int(row[2]) != 1
            or int(row[3]) != 0
            or Path(row[4]) != Path(socket_path)
            or Path(row[5]) != Path(expected_data)
            or int(row[6]) != 0
        ):
            raise RuntimeError(
                "Private database identity mismatch"
            )

        cur.execute(
            "SET SESSION innodb_lock_wait_timeout=5"
        )


def connect_private(socket_path, username, password):
    socket_path = validate_socket(socket_path)

    if username != "getman_recovery_user":
        raise RuntimeError("Unauthorized database user")

    if not isinstance(password, str) or not password:
        raise RuntimeError("Private credential required")

    connection = pymysql.connect(
        unix_socket=socket_path,
        user=username,
        password=password,
        database="getman",
        charset="utf8mb4",
        autocommit=True,
        connect_timeout=5,
        read_timeout=15,
        write_timeout=15,
        local_infile=False
    )

    try:
        verify_identity(
            connection, socket_path, username
        )
        return connection

    except BaseException:
        connection.close()
        raise


def create_private_engine(
    socket_path, username, password
):
    socket_path = validate_socket(socket_path)

    if username != "getman_recovery_user":
        raise RuntimeError("Unauthorized database user")

    if not isinstance(password, str) or not password:
        raise RuntimeError("Private credential required")

    engine = create_engine(
        URL.create(
            "mysql+pymysql",
            database="getman"
        ),
        creator=lambda: connect_private(
            socket_path, username, password
        ),
        poolclass=QueuePool,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=0,
        pool_timeout=10,
        pool_recycle=1800,
        isolation_level="READ COMMITTED"
    )

    @event.listens_for(engine, "checkout")
    def check_connection(
        dbapi_connection,
        connection_record,
        connection_proxy
    ):
        verify_identity(
            dbapi_connection,
            socket_path,
            username
        )

    return engine
