"""Offline unified monitoring regression tests.

Observed readings use synthetic device identities.
No database, network or production access required.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    RawTelemetry,
    DeviceThresholds,
    DeviceSnapshot,
)

from services.telemetry_processor import ReadingQuality

from services.device_status import (
    AlarmStatus,
    Classification,
    Connectivity,
    HealthStatus,
)

from services.device_monitoring_candidate import (
    DeviceMonitoringResult,
    TelemetryFreshness,
    evaluate_monitoring,
)


D = Decimal
NOW = datetime(
    2026, 11, 24, 12, 23, 22,
    tzinfo=timezone.utc,
)


def make_snapshot(
    device_id="TEST-B",
    gas="4.643",
    detector="0.436",
    tank="1.977",
    line="2.002",
    line_limit="1750",
    age=11,
):
    return DeviceSnapshot(
        identity=DeviceIdentity(device_id=device_id),
        telemetry=RawTelemetry(
            device_id=device_id,
            gas_level=D(gas),
            gas_detector=D(detector),
            tank_pressure=D(tank),
            line_pressure=D(line),
            power_level=12,
            log_time=NOW - timedelta(seconds=age),
        ),
        thresholds=DeviceThresholds(
            device_id=device_id,
            ang2_lower_limit=D("8800"),
            ang3_lower_limit=D("750"),
            ang5_lower_limit=D(line_limit),
            ang6_lower_limit=D("8500"),
            http_post_interval=10,
        ),
    )


def monitor(
    source,
    now=NOW,
    previous=None,
    gap=20,
):
    return evaluate_monitoring(
        source,
        now=now,
        previous=previous,
        max_sample_gap_seconds=gap,
    )


def change_telemetry(source, **updates):
    return source.model_copy(
        update={
            "telemetry": source.telemetry.model_copy(
                update=updates
            )
        }
    )


def advance(source, seconds):
    return change_telemetry(
        source,
        log_time=source.telemetry.log_time
        + timedelta(seconds=seconds),
    )


@pytest.mark.parametrize(
    "source, gas, classification, freshness, age",
    [
        (
            make_snapshot(
                "TEST-A", "0.872", "0.210",
                "1.445", "2.087", "250", 11,
            ),
            "17",
            Classification.LOW,
            TelemetryFreshness.CURRENT,
            11,
        ),
        (
            make_snapshot(),
            "93",
            Classification.NORMAL,
            TelemetryFreshness.CURRENT,
            11,
        ),
        (
            make_snapshot(
                "TEST-C", "0.263", "1.646",
                "1.773", "1.211", "1750", 16293,
            ),
            "5",
            Classification.UNKNOWN,
            TelemetryFreshness.STALE,
            16293,
        ),
    ],
)
def test_observed_monitoring(
    source, gas, classification, freshness, age
):
    result = monitor(source)

    assert isinstance(result, DeviceMonitoringResult)
    assert result.device_id == source.identity.device_id
    assert result.identity == source.identity
    assert result.status.classification == classification
    assert result.freshness == freshness
    assert result.sample_age_seconds == age
    assert result.telemetry_record_available
    assert result.threshold_record_available

    assert (
        result.last_known_telemetry.gas_percentage.value
        == D(gas)
    )

    assert result.current_gas_alarm == AlarmStatus.UNKNOWN

    if freshness == TelemetryFreshness.CURRENT:
        assert result.status.connectivity == Connectivity.ONLINE
        assert result.status.system_status == HealthStatus.OK
        assert result.current_telemetry is not None
        assert (
            result.current_telemetry.gas_percentage.value
            == D(gas)
        )
    else:
        assert result.status.connectivity == Connectivity.OFFLINE
        assert result.status.system_status == HealthStatus.FAULT
        assert result.current_telemetry is None


def test_missing_telemetry():
    source = DeviceSnapshot(
        identity=DeviceIdentity(device_id="TEST-D")
    )

    result = monitor(source)

    assert result.freshness == TelemetryFreshness.MISSING
    assert result.status.connectivity == Connectivity.UNKNOWN
    assert result.status.classification == Classification.UNKNOWN
    assert result.current_telemetry is None
    assert result.last_known_telemetry is None
    assert result.sample_age_seconds is None
    assert not result.telemetry_record_available
    assert not result.threshold_record_available


def test_missing_configuration():
    source = make_snapshot().model_copy(
        update={"thresholds": None}
    )

    result = monitor(source)

    assert result.freshness == TelemetryFreshness.UNKNOWN
    assert result.status.connectivity == Connectivity.UNKNOWN
    assert result.current_telemetry is None
    assert result.last_known_telemetry is not None
    assert result.sample_age_seconds == 11
    assert result.telemetry_record_available
    assert not result.threshold_record_available


@pytest.mark.parametrize(
    "timestamp",
    [
        None,
        NOW.replace(tzinfo=None),
        NOW + timedelta(seconds=1),
    ],
)
def test_invalid_timestamp(timestamp):
    source = change_telemetry(
        make_snapshot(), log_time=timestamp
    )

    result = monitor(source)

    assert result.freshness == TelemetryFreshness.UNKNOWN
    assert result.status.connectivity == Connectivity.UNKNOWN
    assert result.sample_age_seconds is None
    assert result.current_telemetry is None
    assert result.last_known_telemetry is None


@pytest.mark.parametrize(
    "age, freshness",
    [
        (0, TelemetryFreshness.CURRENT),
        (40, TelemetryFreshness.CURRENT),
        (41, TelemetryFreshness.STALE),
    ],
)
def test_freshness_boundary(age, freshness):
    result = monitor(make_snapshot(age=age))

    assert result.freshness == freshness
    assert result.sample_age_seconds == age


def test_current_does_not_imply_valid_measurements():
    result = monitor(make_snapshot())

    detector = (
        result.current_telemetry.gas_detector_percentage
    )

    assert result.freshness == TelemetryFreshness.CURRENT
    assert detector.quality == ReadingQuality.INVALID
    assert detector.value is None
    assert result.current_gas_alarm == AlarmStatus.UNKNOWN


def test_duplicate_sample():
    source = make_snapshot()
    first = monitor(source)

    second = monitor(
        source,
        now=NOW + timedelta(seconds=10),
        previous=first.state,
    )

    assert first.high_level_duration_seconds == 0
    assert second.high_level_duration_seconds == 0
    assert (
        second.state.high_level_since
        == first.state.high_level_since
    )


def test_new_sample():
    source = make_snapshot()
    first = monitor(source)

    second = monitor(
        advance(source, 10),
        now=NOW + timedelta(seconds=10),
        previous=first.state,
    )

    assert second.high_level_duration_seconds == 10


def test_excessive_sample_gap():
    source = make_snapshot()
    first = monitor(source)

    second = monitor(
        advance(source, 30),
        now=NOW + timedelta(seconds=30),
        previous=first.state,
    )

    assert second.high_level_duration_seconds == 0


def test_offline_resets_duration():
    source = make_snapshot()
    first = monitor(source)

    second = monitor(
        source,
        now=NOW + timedelta(seconds=41),
        previous=first.state,
    )

    assert second.freshness == TelemetryFreshness.STALE
    assert second.high_level_duration_seconds == 0
    assert second.state.high_level_since is None


def test_latched_issue_survives_offline():
    source = make_snapshot(detector="21")
    first = monitor(source)

    assert first.current_gas_alarm == AlarmStatus.ISSUE
    assert first.latched_gas_alarm == AlarmStatus.ISSUE

    second = monitor(
        source,
        now=NOW + timedelta(seconds=41),
        previous=first.state,
    )

    assert second.current_gas_alarm == AlarmStatus.UNKNOWN
    assert second.latched_gas_alarm == AlarmStatus.ISSUE


def test_latched_issue_survives_invalid_measurement():
    source = make_snapshot(detector="21")
    first = monitor(source)

    updated = change_telemetry(
        advance(source, 10),
        gas_detector=D("0.436"),
    )

    second = monitor(
        updated,
        now=NOW + timedelta(seconds=10),
        previous=first.state,
    )

    assert second.current_gas_alarm == AlarmStatus.UNKNOWN
    assert second.latched_gas_alarm == AlarmStatus.ISSUE


def test_cross_device_previous_state():
    first = monitor(make_snapshot("TEST-A"))

    with pytest.raises(ValueError, match="identity"):
        monitor(
            make_snapshot("TEST-B"),
            previous=first.state,
        )


def test_nested_telemetry_identity_mismatch():
    source = change_telemetry(
        make_snapshot(), device_id="WRONG"
    )

    with pytest.raises(ValueError, match="identity"):
        monitor(source)


def test_nested_threshold_identity_mismatch():
    source = make_snapshot()

    source = source.model_copy(
        update={
            "thresholds": source.thresholds.model_copy(
                update={"device_id": "WRONG"}
            )
        }
    )

    with pytest.raises(ValueError, match="identity"):
        monitor(source)


def test_out_of_order_evaluation():
    source = make_snapshot()
    first = monitor(source)

    with pytest.raises(ValueError, match="Out-of-order"):
        monitor(
            source,
            now=NOW - timedelta(seconds=1),
            previous=first.state,
        )


def test_out_of_order_sample():
    source = make_snapshot()
    first = monitor(source)

    with pytest.raises(ValueError, match="Out-of-order"):
        monitor(
            advance(source, -1),
            previous=first.state,
        )


@pytest.mark.parametrize("gap", [0, -1, True, 1.5])
def test_invalid_gap(gap):
    with pytest.raises(ValueError, match="sample gap"):
        monitor(make_snapshot(), gap=gap)


def test_invalid_snapshot_type():
    with pytest.raises(TypeError, match="DeviceSnapshot"):
        monitor(None)


def test_invalid_previous_type():
    with pytest.raises(TypeError, match="DeviceState"):
        monitor(make_snapshot(), previous={})


def test_utc_normalization():
    ist = timezone(timedelta(hours=5, minutes=30))

    result = monitor(
        make_snapshot(),
        now=NOW.astimezone(ist),
    )

    assert result.state.evaluated_at == NOW
    assert result.state.evaluated_at.tzinfo == timezone.utc
    assert result.sample_age_seconds == 11
    assert result.freshness == TelemetryFreshness.CURRENT
