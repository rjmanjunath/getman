"""Isolated DATA_LOGGER connection configuration.

Disabled by default. No environment loading or automatic connection.
Database privileges must be independently verified before live use.
"""

from datetime import timezone, timedelta

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
)

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL


class DataLoggerConfigurationError(RuntimeError):
    """Invalid or unauthorized source configuration."""


class DataLoggerMySQLConfig(BaseModel):

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
    )

    enabled: bool = False

    host: str = "127.0.0.1"
    port: int = Field(default=3306, ge=1, le=65535)

    database: str = "data_logger"
    driver: str = "mysql+pymysql"

    username: str | None = None
    password: SecretStr | None = None

    source_utc_offset_minutes: int | None = Field(
        default=None,
        ge=-840,
        le=840,
    )

    pool_size: int = Field(default=2, ge=1, le=5)
    max_overflow: int = Field(default=2, ge=0, le=5)

    connect_timeout: int = Field(default=5, ge=1, le=30)
    read_timeout: int = Field(default=5, ge=1, le=30)

    def source_timezone(self) -> timezone:

        if self.source_utc_offset_minutes is None:
            raise DataLoggerConfigurationError(
                "Explicit source timezone required"
            )

        return timezone(
            timedelta(
                minutes=self.source_utc_offset_minutes
            )
        )


def build_source_url(
    config: DataLoggerMySQLConfig,
) -> URL:

    if not config.enabled:
        raise DataLoggerConfigurationError(
            "DATA_LOGGER access is disabled"
        )

    if config.driver != "mysql+pymysql":
        raise DataLoggerConfigurationError(
            "Unsupported source driver"
        )

    if config.database != "data_logger":
        raise DataLoggerConfigurationError(
            "Unauthorized source database"
        )

    if config.host not in ("127.0.0.1", "localhost"):
        raise DataLoggerConfigurationError(
            "Unauthorized source host"
        )

    if (
        not config.username
        or not config.username.strip()
        or config.username != config.username.strip()
    ):
        raise DataLoggerConfigurationError(
            "Dedicated source username required"
        )

    if config.username.lower() == "root":
        raise DataLoggerConfigurationError(
            "Root account is prohibited"
        )

    if (
        config.password is None
        or not config.password.get_secret_value()
    ):
        raise DataLoggerConfigurationError(
            "Dedicated source password required"
        )

    config.source_timezone()

    return URL.create(
        drivername=config.driver,
        username=config.username,
        password=config.password.get_secret_value(),
        host=config.host,
        port=config.port,
        database=config.database,
    )


def create_source_engine(
    config: DataLoggerMySQLConfig,
) -> Engine:

    url = build_source_url(config)

    # SQLAlchemy engine construction is lazy.
    # No connection is opened here.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=config.pool_size,
        max_overflow=config.max_overflow,
        pool_timeout=5,
        pool_recycle=1800,
        echo=False,
        hide_parameters=True,
        connect_args={
            "connect_timeout": config.connect_timeout,
            "read_timeout": config.read_timeout,
            "write_timeout": config.read_timeout,
            "charset": "utf8mb4",
        },
    )
