"""Device state transitions using evaluated telemetry.

No persistence, database access or automatic task completion.
High-level duration is observational evidence only.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from services.device_status import (
    DeviceStatus,
    Connectivity,
    Classification,
    AlarmStatus,
    aware,
)

from services.telemetry_processor import ReadingQuality


HIGH_LEVEL_RAW = Decimal("4.25")


@dataclass(frozen=True, slots=True)
class DeviceState:
    device_id: str
    evaluated_at: datetime
    last_sample_at: datetime | None
    connectivity: Connectivity
    connectivity_since: datetime
    high_level_since: datetime | None
    high_level_sample_at: datetime | None
    gas_alarm_latched: AlarmStatus

    @property
    def high_level_duration_seconds(self) -> float:
        if (
            self.high_level_since is None
            or self.high_level_sample_at is None
        ):
            return 0.0

        return (
            self.high_level_sample_at
            - self.high_level_since
        ).total_seconds()


def update_device_state(
    current: DeviceStatus,
    previous: DeviceState | None = None,
    *,
    max_sample_gap_seconds: int,
) -> DeviceState:

    if (
        type(max_sample_gap_seconds) is not int
        or max_sample_gap_seconds <= 0
    ):
        raise ValueError("Positive sample gap required")

    if not aware(current.evaluated_at):
        raise ValueError("Aware evaluation time required")

    now = current.evaluated_at.astimezone(timezone.utc)

    if previous is not None:
        if previous.device_id != current.device_id:
            raise ValueError("Device identity mismatch")

        if now < previous.evaluated_at:
            raise ValueError("Out-of-order evaluation")

    sample = current.last_log_time

    if aware(sample):
        sample = sample.astimezone(timezone.utc)
    else:
        sample = None

    if sample is not None and sample > now:
        sample = None

    last_sample = (
        previous.last_sample_at if previous else None
    )

    older = (
        sample is not None
        and last_sample is not None
        and sample < last_sample
    )

    if older:
        raise ValueError("Out-of-order telemetry sample")

    newer = (
        sample is not None
        and (last_sample is None or sample > last_sample)
    )

    if newer:
        last_sample = sample

    connectivity_since = now

    if (
        previous is not None
        and previous.connectivity == current.connectivity
    ):
        connectivity_since = previous.connectivity_since

    high_since = None
    high_sample = None

    gas = (
        current.telemetry.gas_percentage
        if current.telemetry is not None
        else None
    )

    eligible = (
        current.connectivity == Connectivity.ONLINE
        and current.classification == Classification.NORMAL
        and sample is not None
        and gas is not None
        and gas.quality == ReadingQuality.VALID
        and gas.raw_value is not None
        and gas.raw_value >= HIGH_LEVEL_RAW
    )

    if eligible:
        if newer:
            high_since = sample
            high_sample = sample

            if (
                previous is not None
                and previous.high_level_since is not None
                and previous.high_level_sample_at is not None
                and previous.connectivity == Connectivity.ONLINE
            ):
                gap = (
                    sample - previous.high_level_sample_at
                ).total_seconds()

                if 0 < gap <= max_sample_gap_seconds:
                    high_since = previous.high_level_since

        elif previous is not None:
            high_since = previous.high_level_since
            high_sample = previous.high_level_sample_at

    latched = (
        previous.gas_alarm_latched
        if previous is not None
        else AlarmStatus.UNKNOWN
    )

    if current.connectivity == Connectivity.ONLINE:
        alarm = current.gas_alarm_status

        if alarm == AlarmStatus.ISSUE:
            latched = AlarmStatus.ISSUE

        elif alarm == AlarmStatus.ALERT:
            if latched != AlarmStatus.ISSUE:
                latched = AlarmStatus.ALERT

        elif alarm == AlarmStatus.SAFE and newer:
            latched = AlarmStatus.SAFE

    return DeviceState(
        device_id=current.device_id,
        evaluated_at=now,
        last_sample_at=last_sample,
        connectivity=current.connectivity,
        connectivity_since=connectivity_since,
        high_level_since=high_since,
        high_level_sample_at=high_sample,
        gas_alarm_latched=latched,
    )
