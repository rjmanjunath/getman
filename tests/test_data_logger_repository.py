from datetime import datetime, timezone

import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    RawTelemetry,
    DeviceThresholds,
    DeviceSnapshot,
)

from backend.integrations.data_logger.repository import (
    InMemoryDeviceRepository,
    RepositoryDataError,
)

from services.device_status import (
    evaluate_device,
    Classification,
    Connectivity,
    AlarmStatus,
)

from services.device_state import update_device_state


NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def snapshot(device_id, gas="3"):
    return DeviceSnapshot(
        identity=DeviceIdentity(device_id=device_id),
        telemetry=RawTelemetry(
            device_id=device_id,
            gas_level=gas,
            gas_detector="4",
            tank_pressure="3",
            line_pressure="2",
            power_level=2,
            log_time=NOW,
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


def repository():
    return InMemoryDeviceRepository([
        snapshot("DEV-003"),
        snapshot("DEV-001"),
        snapshot("DEV-002"),
    ])


def test_get_existing_device():
    result = repository().get_snapshot("DEV-001")
    assert result.identity.device_id == "DEV-001"


def test_missing_device():
    assert repository().get_snapshot("DEV-999") is None


def test_case_sensitive_identity():
    assert repository().get_snapshot("dev-001") is None


def test_duplicate_device_rejected():
    with pytest.raises(RepositoryDataError):
        InMemoryDeviceRepository([
            snapshot("DEV-001"),
            snapshot("DEV-001"),
        ])


def test_empty_repository():
    page = InMemoryDeviceRepository([]).list_snapshots()
    assert page.items == ()
    assert page.next_cursor is None


def test_stable_order():
    page = repository().list_snapshots()

    assert [
        item.identity.device_id for item in page.items
    ] == ["DEV-001", "DEV-002", "DEV-003"]


def test_first_page():
    page = repository().list_snapshots(limit=2)
    assert len(page.items) == 2
    assert page.next_cursor == "DEV-002"


def test_second_page():
    repo = repository()
    first = repo.list_snapshots(limit=2)

    second = repo.list_snapshots(
        limit=2,
        after_device_id=first.next_cursor,
    )

    assert len(second.items) == 1
    assert second.items[0].identity.device_id == "DEV-003"
    assert second.next_cursor is None


def test_exact_page_boundary():
    page = repository().list_snapshots(limit=3)
    assert len(page.items) == 3
    assert page.next_cursor is None


def test_cursor_after_last_device():
    page = repository().list_snapshots(
        after_device_id="DEV-999"
    )

    assert page.items == ()
    assert page.next_cursor is None


def test_pagination_no_duplicates_or_omissions():
    repo = InMemoryDeviceRepository(
        snapshot(f"DEV-{index:04d}")
        for index in range(503)
    )

    found = []
    cursor = None

    while True:
        page = repo.list_snapshots(
            limit=200,
            after_device_id=cursor,
        )

        assert len(page.items) <= 200

        found.extend(
            item.identity.device_id
            for item in page.items
        )

        cursor = page.next_cursor

        if cursor is None:
            break

    assert found == [
        f"DEV-{index:04d}"
        for index in range(503)
    ]


@pytest.mark.parametrize(
    "limit",
    [0, -1, 201, True, 1.5, "10"],
)
def test_invalid_page_size(limit):
    with pytest.raises(ValueError):
        repository().list_snapshots(limit=limit)


@pytest.mark.parametrize(
    "device_id",
    ["", " ", "X" * 46, None, 123],
)
def test_invalid_device_id(device_id):
    with pytest.raises(ValueError):
        repository().get_snapshot(device_id)


@pytest.mark.parametrize(
    "cursor",
    ["", " ", "X" * 46, 123],
)
def test_invalid_cursor(cursor):
    with pytest.raises(ValueError):
        repository().list_snapshots(
            after_device_id=cursor
        )


def test_snapshot_without_telemetry_preserved():
    repo = InMemoryDeviceRepository([
        DeviceSnapshot(
            identity=DeviceIdentity(
                device_id="DEV-001"
            )
        )
    ])

    result = repo.get_snapshot("DEV-001")

    assert result.telemetry is None
    assert result.thresholds is None


def test_complete_device_processing_pipeline():
    repo = repository()

    raw = repo.get_snapshot("DEV-001")
    status = evaluate_device(raw, now=NOW)

    state = update_device_state(
        status,
        max_sample_gap_seconds=60,
    )

    assert status.classification == Classification.NORMAL
    assert status.connectivity == Connectivity.ONLINE
    assert status.gas_alarm_status == AlarmStatus.SAFE
    assert state.device_id == "DEV-001"
    assert state.gas_alarm_latched == AlarmStatus.SAFE


def test_critical_device_processing_pipeline():
    repo = InMemoryDeviceRepository([
        snapshot("DEV-001", gas="0.5")
    ])

    status = evaluate_device(
        repo.get_snapshot("DEV-001"),
        now=NOW,
    )

    assert status.classification == Classification.CRITICAL
    assert status.operation_status == AlarmStatus.ISSUE
