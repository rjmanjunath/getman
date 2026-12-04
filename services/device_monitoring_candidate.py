"""GETMAN unified device monitoring candidate.

Pure evaluation layer.
No database, network, persistence or task execution.
Reference conversions do not establish physical calibration.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    DeviceSnapshot,
)

from services.telemetry_processor import (
    ProcessedTelemetry,
)

from services.device_status import (
    AlarmStatus,
    Connectivity,
    DeviceStatus,
    aware,
    evaluate_device,
)

from services.device_state import (
    DeviceState,
    update_device_state,
)


class TelemetryFreshness(str, Enum):
    CURRENT = "CURRENT"
    STALE = "STALE"
    UNKNOWN = "UNKNOWN"
    MISSING = "MISSING"


@dataclass(frozen=True, slots=True)
class DeviceMonitoringResult:
    identity: DeviceIdentity
    status: DeviceStatus
    state: DeviceState
    freshness: TelemetryFreshness
    sample_age_seconds: float | None
    telemetry_record_available: bool
    threshold_record_available: bool

    @property
    def device_id(self) -> str:
        return self.identity.device_id

    @property
    def current_telemetry(self) -> ProcessedTelemetry | None:
        if self.freshness == TelemetryFreshness.CURRENT:
            return self.status.telemetry
        return None

    @property
    def last_known_telemetry(self) -> ProcessedTelemetry | None:
        # Latest supplied measurement, not persisted history.
        # Reject measurements with invalid or future timestamps.
        if self.sample_age_seconds is None:
            return None
        return self.status.telemetry

    @property
    def current_gas_alarm(self) -> AlarmStatus:
        return self.status.gas_alarm_status

    @property
    def latched_gas_alarm(self) -> AlarmStatus:
        return self.state.gas_alarm_latched

    @property
    def high_level_duration_seconds(self) -> float:
        return self.state.high_level_duration_seconds


def evaluate_monitoring(
    snapshot: DeviceSnapshot,
    *,
    now: datetime,
    max_sample_gap_seconds: int,
    previous: DeviceState | None = None,
) -> DeviceMonitoringResult:
    """Evaluate one validated device snapshot.

    Previous state must belong to the same device.
    Sample gap policy is supplied explicitly by the caller.
    High-level duration is observational evidence only.
    """

    if not isinstance(snapshot, DeviceSnapshot):
        raise TypeError("DeviceSnapshot required")

    if not aware(now):
        raise ValueError("Aware evaluation time required")

    if (
        type(max_sample_gap_seconds) is not int
        or max_sample_gap_seconds <= 0
    ):
        raise ValueError("Positive sample gap required")

    if previous is not None:
        if not isinstance(previous, DeviceState):
            raise TypeError("DeviceState required")

        if previous.device_id != snapshot.identity.device_id:
            raise ValueError("Device identity mismatch")

    # Recheck nested identity consistency.
    # model_copy can bypass Pydantic validation.
    for record in (snapshot.telemetry, snapshot.thresholds):
        if record is not None:
            if record.device_id != snapshot.identity.device_id:
                raise ValueError("Device identity mismatch")

    now = now.astimezone(timezone.utc)

    status = evaluate_device(snapshot, now=now)

    state = update_device_state(
        status,
        previous,
        max_sample_gap_seconds=max_sample_gap_seconds,
    )

    sample_age = None
    sample = status.last_log_time

    if aware(sample):
        sample = sample.astimezone(timezone.utc)

        if sample <= now:
            sample_age = (now - sample).total_seconds()

    if snapshot.telemetry is None:
        freshness = TelemetryFreshness.MISSING

    elif sample_age is None:
        freshness = TelemetryFreshness.UNKNOWN

    elif status.connectivity == Connectivity.ONLINE:
        freshness = TelemetryFreshness.CURRENT

    elif status.connectivity == Connectivity.OFFLINE:
        freshness = TelemetryFreshness.STALE

    else:
        freshness = TelemetryFreshness.UNKNOWN

    return DeviceMonitoringResult(
        identity=snapshot.identity,
        status=status,
        state=state,
        freshness=freshness,
        sample_age_seconds=sample_age,
        telemetry_record_available=(
            snapshot.telemetry is not None
        ),
        threshold_record_available=(
            snapshot.thresholds is not None
        ),
    )
