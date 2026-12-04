"""Restricted Datalogger authentication connection."""

import json
import os
import stat
import re


class ConnectionConfigurationError(RuntimeError):
    pass


def load_private_config(path):

    if not os.path.isabs(path):
        raise ConnectionConfigurationError(
            "Absolute configuration path required"
        )

    fd = os.open(
        path,
        os.O_RDONLY |
        os.O_NOFOLLOW |
        os.O_NONBLOCK
    )

    with os.fdopen(fd, "r", encoding="utf-8") as f:

        info = os.fstat(f.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise ConnectionConfigurationError(
                "Regular file required"
            )

        if info.st_uid != os.geteuid():
            raise ConnectionConfigurationError(
                "Invalid configuration owner"
            )

        if stat.S_IMODE(info.st_mode) != 0o600:
            raise ConnectionConfigurationError(
                "Invalid configuration permissions"
            )

        if not 1 <= info.st_size <= 4096:
            raise ConnectionConfigurationError(
                "Invalid configuration size"
            )

        raw = f.read(4097)

        if len(raw) > 4096:
            raise ConnectionConfigurationError(
                "Configuration exceeds limit"
            )

        config = json.loads(raw)

    if not isinstance(config, dict):
        raise ConnectionConfigurationError(
            "Invalid configuration"
        )

    if set(config) != {"password"}:
        raise ConnectionConfigurationError(
            "Unexpected configuration fields"
        )

    password = config["password"]

    if not isinstance(password, str):
        raise ConnectionConfigurationError(
            "Invalid credential type"
        )

    if not re.fullmatch(r"[0-9a-f]{64}", password):
        raise ConnectionConfigurationError(
            "Invalid credential format"
        )

    return password


def create_connection_factory(
    config_path, *,
    connect,
    dictionary_cursor
):

    if not callable(connect):
        raise ConnectionConfigurationError(
            "Invalid connector"
        )

    def connection():

        password = load_private_config(config_path)

        return connect(
            host="127.0.0.1",
            port=3306,
            user="getman_datalogger",
            password=password,
            database='getman_auth_private',
            charset="utf8mb4",
            cursorclass=dictionary_cursor,
            connect_timeout=3,
            read_timeout=5,
            write_timeout=5,
            autocommit=True,
            local_infile=False
        )

    return connection
