"""Map selected DATA_LOGGER records to GETMAN models.

No SQL execution, credentials or database access.
Source timezone must be explicitly configured.
"""

from collections.abc import Mapping
from datetime import datetime, timezone, timedelta

from pydantic import ValidationError

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    RawTelemetry,
    DeviceThresholds,
    DeviceSnapshot,
)

from backend.integrations.data_logger.repository import (
    RepositoryDataError,
    validate_device_id,
)


def normalize_timestamp(
    value: datetime | None,
    *,
    source_timezone: timezone | None,
) -> datetime | None:

    if value is None:
        return None

    if not isinstance(value, datetime):
        raise RepositoryDataError(
            "Invalid source timestamp type"
        )

    if value.tzinfo is None or value.utcoffset() is None:
        if not isinstance(source_timezone, timezone):
            raise RepositoryDataError(
                "Explicit fixed source timezone required"
            )

        value = value.replace(
            tzinfo=source_timezone
        )

    return value.astimezone(timezone.utc)


def selected_fields(record, fields):
    return {
        field: record.get(field)
        for field in fields
    }


def verify_record_identity(record, device_id):
    if record is None:
        return

    if record.get("device_id") != device_id:
        raise RepositoryDataError(
            "Source record identity mismatch"
        )


def map_snapshot(
    device: Mapping,
    *,
    telemetry: Mapping | None = None,
    analog: Mapping | None = None,
    slave_config: Mapping | None = None,
    home_config: Mapping | None = None,
    source_timezone: timezone | None = None,
) -> DeviceSnapshot:

    try:
        device_id = device.get("device_id")
        validate_device_id(device_id)

        for record in (
            telemetry,
            analog,
            slave_config,
            home_config,
        ):
            verify_record_identity(
                record, device_id
            )

        identity = DeviceIdentity(
            device_id=device_id,
            customer_name=device.get(
                "customer_name"
            ),
            device_location=device.get("address"),
            coordinates=device.get("coordinates"),
            product_model=(
                home_config.get("product_model")
                if home_config is not None
                else None
            ),
            firmware_version=(
                home_config.get("firmware_version")
                if home_config is not None
                else None
            ),
        )

        raw = None

        if telemetry is not None:
            raw = RawTelemetry(
                device_id=device_id,
                **selected_fields(
                    telemetry,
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
                    ),
                ),
                log_time=normalize_timestamp(
                    telemetry.get("log_time"),
                    source_timezone=source_timezone,
                ),
            )

        thresholds = None

        if analog is not None or slave_config is not None:
            limits = selected_fields(
                analog if analog is not None else {},
                (
                    "ang2_lower_limit",
                    "ang3_lower_limit",
                    "ang5_lower_limit",
                    "ang6_lower_limit",
                ),
            )

            thresholds = DeviceThresholds(
                device_id=device_id,
                **limits,
                http_post_interval=(
                    slave_config.get(
                        "http_post_interval"
                    )
                    if slave_config is not None
                    else None
                ),
            )

        return DeviceSnapshot(
            identity=identity,
            telemetry=raw,
            thresholds=thresholds,
        )

    except (ValidationError, ValueError):
        raise RepositoryDataError(
            "Invalid DATA_LOGGER source record"
        ) from None
