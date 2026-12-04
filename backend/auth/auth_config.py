import os
import stat

from pathlib import Path
from dataclasses import dataclass
from functools import lru_cache

from cryptography.hazmat.primitives.serialization import (
    load_pem_private_key
)

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey
)

from backend.config import get_settings


@dataclass(frozen=True)
class AuthConfig:
    key_id: str
    issuer: str
    audience: str
    key_file: Path


def auth_config():
    settings=get_settings()

    if settings.app_env=="development":

        return AuthConfig(
            "getman-dev-v1",
            "getman-dev",
            "getman-dev-api",
            Path(".env.development.jwt.pem")
        )

    if settings.app_env!="production":
        raise RuntimeError("Unsupported application environment")

    if not settings.jwt_private_key_file:
        raise RuntimeError("Production JWT key is required")

    path=Path(settings.jwt_private_key_file)

    if not path.is_absolute():
        raise RuntimeError("Absolute JWT key path required")

    if path.name.startswith(".env.development"):
        raise RuntimeError("Development JWT key forbidden")

    return AuthConfig(
        "getman-prod-v1",
        "getman-prod",
        "getman-prod-api",
        path
    )


@lru_cache(maxsize=1)
def signing_key():

    config=auth_config()

    fd=os.open(
        config.key_file,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    )

    with os.fdopen(fd,"rb") as f:

        info=os.fstat(f.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("Invalid signing key file")

        if info.st_uid!=os.getuid():
            raise RuntimeError("Invalid signing key owner")

        if stat.S_IMODE(info.st_mode)!=0o600:
            raise RuntimeError("Invalid signing key permissions")

        if not 0 < info.st_size <= 16384:
            raise RuntimeError("Invalid signing key size")

        data=f.read(16385)

    key=load_pem_private_key(data,password=None)

    if not isinstance(key,Ed25519PrivateKey):
        raise RuntimeError("Invalid signing key algorithm")

    return key
