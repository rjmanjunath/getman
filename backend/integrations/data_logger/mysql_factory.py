"""Guarded DATA_LOGGER repository initialization."""

from dataclasses import dataclass

from sqlalchemy.engine import Engine

from backend.integrations.data_logger.mysql_config import (
    DataLoggerMySQLConfig,
    DataLoggerConfigurationError,
    build_source_url,
    create_source_engine,
)

from backend.integrations.data_logger.mysql_repository import (
    MySQLDeviceRepository,
)


@dataclass(frozen=True)
class DataLoggerRepositoryHandle:
    """Repository and its owned connection pool."""

    repository: MySQLDeviceRepository
    engine: Engine

    def close(self) -> None:
        """Dispose the owned SQLAlchemy connection pool."""
        self.engine.dispose()


def create_data_logger_repository(
    config: DataLoggerMySQLConfig,
) -> DataLoggerRepositoryHandle:
    """Construct a validated lazy repository.

    This function does not establish a database connection.
    Database privileges must be verified independently.
    """

    if not isinstance(config, DataLoggerMySQLConfig):
        raise DataLoggerConfigurationError(
            "Invalid DATA_LOGGER configuration type"
        )

    if not config.enabled:
        raise DataLoggerConfigurationError(
            "DATA_LOGGER integration is disabled"
        )

    build_source_url(config)
    source_timezone = config.source_timezone()

    engine = create_source_engine(config)

    try:
        repository = MySQLDeviceRepository(
            engine,
            source_timezone=source_timezone,
        )

        return DataLoggerRepositoryHandle(
            repository=repository,
            engine=engine,
        )

    except Exception:
        engine.dispose()
        raise
