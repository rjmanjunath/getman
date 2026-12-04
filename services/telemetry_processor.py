"""Pure telemetry conversion using the GASMAN reference profile.

Reference formulas are not physical calibration certification.
No database, network, cache or application dependencies.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from enum import StrEnum

from backend.integrations.data_logger.models import RawTelemetry


class ReadingQuality(StrEnum):
    VALID = "VALID"
    MISSING = "MISSING"
    INVALID = "INVALID"


@dataclass(frozen=True, slots=True)
class SensorReading:
    raw_value: Decimal | None
    value: Decimal | None
    quality: ReadingQuality


@dataclass(frozen=True, slots=True)
class ProcessedTelemetry:
    device_id: str
    gas_percentage: SensorReading
    gas_detector_percentage: SensorReading
    tank_pressure_bar: SensorReading
    line_pressure_bar: SensorReading
    conversion_profile: str = "GASMAN_REFERENCE_V1"


def scale_reading(
    raw: Decimal | None,
    *,
    input_min: Decimal,
    input_max: Decimal,
    output_max: Decimal,
    precision: Decimal,
) -> SensorReading:

    if raw is None:
        return SensorReading(
            None, None, ReadingQuality.MISSING
        )

    if (
        not raw.is_finite()
        or raw < input_min
        or raw > input_max
    ):
        return SensorReading(
            raw, None, ReadingQuality.INVALID
        )

    with localcontext() as context:
        context.prec = 28

        value = (
            (raw - input_min)
            / (input_max - input_min)
            * output_max
        ).quantize(
            precision,
            rounding=ROUND_HALF_UP,
        )

    return SensorReading(
        raw, value, ReadingQuality.VALID
    )


def process_telemetry(
    telemetry: RawTelemetry,
) -> ProcessedTelemetry:

    return ProcessedTelemetry(
        device_id=telemetry.device_id,

        gas_percentage=scale_reading(
            telemetry.gas_level,
            input_min=Decimal("0"),
            input_max=Decimal("5"),
            output_max=Decimal("100"),
            precision=Decimal("1"),
        ),

        gas_detector_percentage=scale_reading(
            telemetry.gas_detector,
            input_min=Decimal("4"),
            input_max=Decimal("20"),
            output_max=Decimal("100"),
            precision=Decimal("1"),
        ),

        tank_pressure_bar=scale_reading(
            telemetry.tank_pressure,
            input_min=Decimal("0"),
            input_max=Decimal("5"),
            output_max=Decimal("20"),
            precision=Decimal("0.01"),
        ),

        line_pressure_bar=scale_reading(
            telemetry.line_pressure,
            input_min=Decimal("0"),
            input_max=Decimal("5"),
            output_max=Decimal("2"),
            precision=Decimal("0.0001"),
        ),
    )
