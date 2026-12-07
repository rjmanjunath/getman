"""Isolated local DATA_LOGGER monitoring connection."""

import os
import stat
from pathlib import Path

from pydantic import SecretStr
from sqlalchemy import event

from backend.database_local import require_local_environment

from backend.integrations.data_logger.mysql_config import (
    DataLoggerMySQLConfig,
)

from backend.integrations.data_logger.mysql_factory import (
    create_data_logger_repository,
)

EXPECTED = (
    "data_logger",
    "getman_local_telemetry@127.0.0.1",
    "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
)


def read_password():
    path = (
        Path.home()
        / ".config/getman-local/telemetry.password"
    )

    fd = os.open(
        path,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
    )

    with os.fdopen(fd) as stream:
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


def open_local_repository():

    require_local_environment()

    config = DataLoggerMySQLConfig(
        enabled=True,
        host="127.0.0.1",
        port=3306,
        database="data_logger",
        username="getman_local_telemetry",
        password=SecretStr(read_password()),
        source_utc_offset_minutes=0,
        pool_size=2,
        max_overflow=0,
    )

    handle = create_data_logger_repository(config)

    @event.listens_for(handle.engine, "checkout")
    def verify(connection, record, proxy):

        try:
            require_local_environment()

            with connection.cursor() as cursor:

                cursor.execute(
                    "SELECT DATABASE(), "
                    "CURRENT_USER(), @@server_uuid"
                )

                if cursor.fetchone() != EXPECTED:
                    raise RuntimeError(
                        "Local telemetry identity mismatch"
                    )

                cursor.execute(
                    "SET SESSION TRANSACTION READ ONLY"
                )

        except BaseException:
            record.invalidate()
            raise

    return handle
