"""GETMAN DATA_LOGGER integration data contracts.

No database connections or sensor conversions.
Raw source values are preserved for validation.
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class IntegrationModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
    )


class DeviceIdentity(IntegrationModel):
    device_id: str = Field(min_length=1, max_length=45)
    customer_name: str | None = None
    device_location: str | None = None
    coordinates: str | None = None
    product_model: str | None = None
    firmware_version: str | None = None


class RawTelemetry(IntegrationModel):
    device_id: str = Field(min_length=1, max_length=45)

    gas_level: Decimal | None = None
    gas_detector: Decimal | None = None
    tank_pressure: Decimal | None = None
    line_pressure: Decimal | None = None
    power_level: int | None = None

    meter1: str | None = None
    meter2: str | None = None
    meter3: str | None = None
    meter4: str | None = None

    log_time: datetime | None = None


class DeviceThresholds(IntegrationModel):
    device_id: str = Field(min_length=1, max_length=45)

    ang2_lower_limit: Decimal | None = None
    ang3_lower_limit: Decimal | None = None
    ang5_lower_limit: Decimal | None = None
    ang6_lower_limit: Decimal | None = None

    http_post_interval: int | None = None


class DeviceSnapshot(IntegrationModel):
    identity: DeviceIdentity
    telemetry: RawTelemetry | None = None
    thresholds: DeviceThresholds | None = None


    @model_validator(mode="after")
    def validate_device_consistency(self):
        device_id = self.identity.device_id

        if (
            self.telemetry is not None
            and self.telemetry.device_id != device_id
        ):
            raise ValueError(
                "Telemetry device ID does not match identity"
            )

        if (
            self.thresholds is not None
            and self.thresholds.device_id != device_id
        ):
            raise ValueError(
                "Threshold device ID does not match identity"
            )

        return self
