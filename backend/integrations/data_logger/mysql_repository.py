"""Internal DATA_LOGGER current-device repository.

Uses fixed SELECT queries and an injected source engine.
Live access requires separate authorization and verified grants.
"""

from datetime import timezone

from sqlalchemy.exc import SQLAlchemyError

from backend.integrations.data_logger.models import DeviceSnapshot
from backend.integrations.data_logger.mapper import map_snapshot
from backend.integrations.data_logger.mysql_queries import (
    GET_QUERY,
    FIRST_PAGE_QUERY,
    NEXT_PAGE_QUERY,
)
from backend.integrations.data_logger.repository import (
    DevicePage,
    RepositoryUnavailable,
    RepositoryDataError,
    DEFAULT_PAGE_SIZE,
    validate_device_id,
    validate_page_request,
)


def map_joined_row(row, *, source_timezone):

    def optional_record(id_column, fields):
        if row[id_column] is None:
            return None

        return {
            "device_id": row[id_column],
            **{field: row[field] for field in fields},
        }

    try:
        return map_snapshot(
            {
                "device_id": row["device_id"],
                "customer_name": row["customer_name"],
                "address": row["address"],
                "coordinates": row["coordinates"],
            },
            telemetry=optional_record(
                "telemetry_id",
                (
                    "gas_level",
                    "gas_detector",
                    "tank_pressure",
                    "line_pressure",
                    "power_level",
                    "meter1",
                    "meter2",
                    "meter3",
                    "meter4",
                    "log_time",
                ),
            ),
            analog=optional_record(
                "analog_id",
                (
                    "ang2_lower_limit",
                    "ang3_lower_limit",
                    "ang5_lower_limit",
                    "ang6_lower_limit",
                ),
            ),
            slave_config=optional_record(
                "slave_id",
                ("http_post_interval",),
            ),
            home_config=optional_record(
                "home_id",
                ("product_model", "firmware_version"),
            ),
            source_timezone=source_timezone,
        )

    except (KeyError, TypeError):
        raise RepositoryDataError(
            "Incomplete source query result"
        ) from None


class MySQLDeviceRepository:

    def __init__(self, engine, *, source_timezone: timezone):

        if not isinstance(source_timezone, timezone):
            raise ValueError(
                "Explicit fixed source timezone required"
            )

        if (
            engine.url.database != "data_logger"
            or engine.url.drivername != "mysql+pymysql"
            or engine.url.host not in (
                "localhost", "127.0.0.1"
            )
        ):
            raise ValueError(
                "Invalid DATA_LOGGER source engine"
            )

        self._engine = engine
        self._source_timezone = source_timezone

    def _fetch(self, statement, parameters, maximum):
        try:
            with self._engine.connect() as connection:
                result = connection.execute(
                    statement, parameters
                )
                rows = result.mappings().fetchmany(
                    maximum + 1
                )

        except SQLAlchemyError:
            raise RepositoryUnavailable(
                "DATA_LOGGER source unavailable"
            ) from None

        if len(rows) > maximum:
            raise RepositoryDataError(
                "Unexpected source result size"
            )

        return rows

    def _map(self, row):
        return map_joined_row(
            row,
            source_timezone=self._source_timezone,
        )

    def get_snapshot(
        self, device_id: str
    ) -> DeviceSnapshot | None:

        validate_device_id(device_id)

        rows = self._fetch(
            GET_QUERY,
            {"device_id": device_id},
            2,
        )

        if not rows:
            return None

        if len(rows) != 1:
            raise RepositoryDataError(
                "Duplicate source device identity"
            )

        snapshot = self._map(rows[0])

        if snapshot.identity.device_id != device_id:
            raise RepositoryDataError(
                "Unexpected source device identity"
            )

        return snapshot

    def list_snapshots(
        self,
        *,
        limit: int = DEFAULT_PAGE_SIZE,
        after_device_id: str | None = None,
    ) -> DevicePage:

        validate_page_request(limit, after_device_id)

        parameters = {"fetch_limit": limit + 1}

        if after_device_id is None:
            statement = FIRST_PAGE_QUERY
        else:
            statement = NEXT_PAGE_QUERY
            parameters["after_device_id"] = after_device_id

        rows = self._fetch(
            statement, parameters, limit + 1
        )

        snapshots = tuple(self._map(row) for row in rows)

        previous = after_device_id

        for snapshot in snapshots:
            device_id = snapshot.identity.device_id

            if previous is not None and device_id <= previous:
                raise RepositoryDataError(
                    "Duplicate or unordered source device"
                )

            previous = device_id

        items = snapshots[:limit]

        next_cursor = (
            items[-1].identity.device_id
            if len(snapshots) > limit
            else None
        )

        return DevicePage(
            items=items,
            next_cursor=next_cursor,
        )
