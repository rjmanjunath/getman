
from dataclasses import dataclass, field
from threading import RLock

from backend.recovery_database import (
    validate_socket,
    create_private_engine,
    connect_private,
)


@dataclass(frozen=True)
class RecoveryConfiguration:
    socket_path: str
    username: str
    password: str = field(repr=False)


_configuration = None
_lock = RLock()


def configure_recovery(socket_path, password):
    global _configuration

    with _lock:
        if _configuration is not None:
            raise RuntimeError(
                "Recovery runtime already configured"
            )

        socket_path = validate_socket(socket_path)

        if not isinstance(password, str) or not password:
            raise RuntimeError(
                "Private credential required"
            )

        _configuration = RecoveryConfiguration(
            socket_path=socket_path,
            username="getman_recovery_user",
            password=password,
        )


def require_configuration():
    with _lock:
        if _configuration is None:
            raise RuntimeError(
                "Isolated recovery runtime not configured"
            )

        return _configuration


def recovery_engine():
    cfg = require_configuration()

    return create_private_engine(
        cfg.socket_path,
        cfg.username,
        cfg.password,
    )


def recovery_connection():
    cfg = require_configuration()

    return connect_private(
        cfg.socket_path,
        cfg.username,
        cfg.password,
    )
