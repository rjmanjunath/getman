from datetime import datetime, timezone, timedelta

import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    RawTelemetry,
    DeviceThresholds,
    DeviceSnapshot,
)

from services.device_status import (
    evaluate_device,
    Connectivity,
    AlarmStatus,
)

from services.device_state import update_device_state


BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


def status(
    sample_seconds=0,
    evaluation_seconds=None,
    gas="4.5",
    detector="4",
    device_id="TEST-001",
):
    if evaluation_seconds is None:
        evaluation_seconds = sample_seconds

    snapshot = DeviceSnapshot(
        identity=DeviceIdentity(device_id=device_id),
        telemetry=RawTelemetry(
            device_id=device_id,
            gas_level=gas,
            gas_detector=detector,
            tank_pressure="3",
            line_pressure="2",
            power_level=2,
            log_time=BASE + timedelta(
                seconds=sample_seconds
            ),
        ),
        thresholds=DeviceThresholds(
            device_id=device_id,
            ang2_lower_limit="8000",
            ang3_lower_limit="1000",
            ang5_lower_limit="500",
            ang6_lower_limit="1000",
            http_post_interval=30,
        ),
    )

    return evaluate_device(
        snapshot,
        now=BASE + timedelta(
            seconds=evaluation_seconds
        ),
    )


def advance(current, previous=None):
    return update_device_state(
        current,
        previous,
        max_sample_gap_seconds=60,
    )


def test_initial_state():
    state = advance(status())

    assert state.connectivity == Connectivity.ONLINE
    assert state.connectivity_since == BASE
    assert state.high_level_since == BASE
    assert state.high_level_duration_seconds == 0
    assert state.gas_alarm_latched == AlarmStatus.SAFE


def test_new_sample_advances_duration():
    first = advance(status())
    second = advance(status(30), first)

    assert second.high_level_since == BASE
    assert second.high_level_duration_seconds == 30


def test_duplicate_does_not_advance_duration():
    first = advance(status())
    second = advance(
        status(0, evaluation_seconds=30),
        first,
    )

    assert second.high_level_duration_seconds == 0


def test_excessive_gap_resets_duration():
    first = advance(status())
    second = advance(status(61), first)

    assert second.high_level_duration_seconds == 0
    assert second.high_level_since == (
        BASE + timedelta(seconds=61)
    )


def test_gap_boundary():
    first = advance(status())
    second = advance(status(60), first)

    assert second.high_level_duration_seconds == 60


@pytest.mark.parametrize(
    "gas",
    ["4.249", "2", "0", None, "6"],
)
def test_insufficient_or_invalid_gas_resets(gas):
    first = advance(status())
    second = advance(status(30, gas=gas), first)

    assert second.high_level_since is None
    assert second.high_level_duration_seconds == 0


def test_exact_high_level_boundary():
    state = advance(status(gas="4.25"))
    assert state.high_level_since == BASE


def test_offline_resets_high_level():
    first = advance(status())

    second = advance(
        status(0, evaluation_seconds=121),
        first,
    )

    assert second.connectivity == Connectivity.OFFLINE
    assert second.high_level_since is None
    assert second.connectivity_since == (
        BASE + timedelta(seconds=121)
    )


def test_online_transition():
    first = advance(
        status(0, evaluation_seconds=121)
    )

    second = advance(status(130), first)

    assert second.connectivity == Connectivity.ONLINE
    assert second.connectivity_since == (
        BASE + timedelta(seconds=130)
    )
    assert second.high_level_duration_seconds == 0


def test_unchanged_connectivity_preserves_since():
    first = advance(status())
    second = advance(status(30), first)

    assert second.connectivity_since == BASE


def test_out_of_order_sample_rejected():
    first = advance(status(30))

    with pytest.raises(ValueError):
        advance(
            status(10, evaluation_seconds=40),
            first,
        )


def test_out_of_order_evaluation_rejected():
    first = advance(status(30))

    with pytest.raises(ValueError):
        advance(status(20), first)


def test_device_mismatch_rejected():
    first = advance(status())

    with pytest.raises(ValueError):
        advance(
            status(30, device_id="TEST-002"),
            first,
        )


def test_alarm_preserved_when_offline():
    first = advance(status(detector="10"))

    second = advance(
        status(
            0,
            evaluation_seconds=121,
            detector="10",
        ),
        first,
    )

    assert second.gas_alarm_latched == AlarmStatus.ISSUE


def test_alarm_preserved_when_unknown():
    first = advance(status(detector="10"))
    second = advance(
        status(30, detector=None),
        first,
    )

    assert second.gas_alarm_latched == AlarmStatus.ISSUE


def test_alert_does_not_clear_issue():
    first = advance(status(detector="10"))
    second = advance(
        status(30, detector="7"),
        first,
    )

    assert second.gas_alarm_latched == AlarmStatus.ISSUE


def test_new_safe_sample_clears_alarm():
    first = advance(status(detector="10"))
    second = advance(
        status(30, detector="4"),
        first,
    )

    assert second.gas_alarm_latched == AlarmStatus.SAFE


def test_duplicate_safe_sample_cannot_clear_alarm():
    first = advance(status(detector="10"))

    second = advance(
        status(
            0,
            evaluation_seconds=10,
            detector="4",
        ),
        first,
    )

    assert second.gas_alarm_latched == AlarmStatus.ISSUE


def test_future_sample_cannot_start_duration():
    state = advance(
        status(30, evaluation_seconds=0)
    )

    assert state.high_level_since is None
    assert state.last_sample_at is None


@pytest.mark.parametrize("gap", [0, -1, True])
def test_invalid_gap_rejected(gap):
    with pytest.raises(ValueError):
        update_device_state(
            status(),
            max_sample_gap_seconds=gap,
        )
