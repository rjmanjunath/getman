"""GETMAN dashboard executor isolated regression tests."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    DeviceSnapshot,
    DeviceThresholds,
    RawTelemetry,
)
from backend.integrations.data_logger.repository import DevicePage
from services.device_dashboard_executor_candidate import (
    RepositoryDashboardQueryExecutor,
)
from services.device_dashboard_query_candidate import DashboardQuery


def make_snapshot(device_id="TEST-A"):
    now = datetime.now(timezone.utc)

    return DeviceSnapshot(
        identity=DeviceIdentity(device_id=device_id),
        telemetry=RawTelemetry(
            device_id=device_id,
            gas_level=Decimal("4.643"),
            gas_detector=Decimal("0.436"),
            tank_pressure=Decimal("1.977"),
            line_pressure=Decimal("2.002"),
            power_level=12,
            log_time=now - timedelta(seconds=2),
        ),
        thresholds=DeviceThresholds(
            device_id=device_id,
            ang2_lower_limit=Decimal("8800"),
            ang3_lower_limit=Decimal("750"),
            ang5_lower_limit=Decimal("1750"),
            ang6_lower_limit=Decimal("8500"),
            http_post_interval=10,
        ),
    )


class FakeRepository:

    def __init__(self, snapshots):
        self.snapshots = tuple(snapshots)
        self.calls = []

    def list_snapshots(self, *, limit, after_device_id=None):
        self.calls.append((limit, after_device_id))

        remaining = [
            item for item in self.snapshots
            if after_device_id is None
            or item.identity.device_id > after_device_id
        ]

        selected = remaining[:limit]
        more = len(remaining) > limit

        return DevicePage(
            items=tuple(selected),
            next_cursor=(
                selected[-1].identity.device_id
                if more and selected else None
            ),
        )


def make_executor(repository, max_devices=10000):
    return RepositoryDashboardQueryExecutor(
        repository,
        max_sample_gap_seconds=20,
        max_devices=max_devices,
    )


def principal():
    return SimpleNamespace(subject="test-principal")





def test_empty_repository():
    repository = FakeRepository([])
    executor = make_executor(repository)

    assert executor._load_snapshots() == []
    assert repository.calls == [(200, None)]


def test_single_page_retrieval():
    repository = FakeRepository([
        make_snapshot("TEST-A"),
        make_snapshot("TEST-B"),
    ])

    result = make_executor(repository)._load_snapshots()

    assert [x.identity.device_id for x in result] == [
        "TEST-A", "TEST-B",
    ]
    assert len(repository.calls) == 1


def test_multiple_cursor_pages():
    class PagedRepository:
        def __init__(self):
            self.calls = []

        def list_snapshots(self, *, limit, after_device_id=None):
            self.calls.append((limit, after_device_id))

            if after_device_id is None:
                return DevicePage(
                    (make_snapshot("TEST-A"), make_snapshot("TEST-B")),
                    "TEST-B",
                )

            if after_device_id == "TEST-B":
                return DevicePage(
                    (make_snapshot("TEST-C"),),
                    None,
                )

            raise AssertionError("Unexpected cursor")

    repository = PagedRepository()
    result = make_executor(repository)._load_snapshots()

    assert [x.identity.device_id for x in result] == [
        "TEST-A", "TEST-B", "TEST-C",
    ]
    assert repository.calls == [
        (200, None),
        (200, "TEST-B"),
    ]


def test_invalid_repository_page_rejected():
    class InvalidRepository:
        def list_snapshots(self, **kwargs):
            return None

    with pytest.raises(ValueError, match="Invalid repository page"):
        make_executor(InvalidRepository())._load_snapshots()


def test_page_items_must_be_tuple():
    class InvalidRepository:
        def list_snapshots(self, **kwargs):
            return DevicePage(items=[], next_cursor=None)

    with pytest.raises(ValueError, match="Invalid repository page items"):
        make_executor(InvalidRepository())._load_snapshots()


def test_page_exceeding_limit_rejected():
    class OversizedRepository:
        def list_snapshots(self, **kwargs):
            return DevicePage(
                tuple(make_snapshot(f"TEST-{i:03d}") for i in range(201)),
                None,
            )

    with pytest.raises(ValueError, match="exceeds limit"):
        make_executor(OversizedRepository())._load_snapshots()


def test_cursor_without_records_rejected():
    class InvalidRepository:
        def list_snapshots(self, **kwargs):
            return DevicePage((), "TEST-A")

    with pytest.raises(ValueError, match="Cursor without"):
        make_executor(InvalidRepository())._load_snapshots()


def test_cursor_mismatch_rejected():
    class InvalidRepository:
        def list_snapshots(self, **kwargs):
            return DevicePage(
                (make_snapshot("TEST-A"),),
                "TEST-Z",
            )

    with pytest.raises(ValueError, match="cursor mismatch"):
        make_executor(InvalidRepository())._load_snapshots()


def test_duplicate_device_identity_rejected():
    class InvalidRepository:
        def list_snapshots(self, *, limit, after_device_id=None):
            if after_device_id is None:
                return DevicePage(
                    (make_snapshot("TEST-A"),),
                    "TEST-A",
                )
            return DevicePage(
                (make_snapshot("TEST-A"),),
                None,
            )

    with pytest.raises(ValueError):
        make_executor(InvalidRepository())._load_snapshots()


def test_maximum_population_enforced():
    repository = FakeRepository([
        make_snapshot("TEST-A"),
        make_snapshot("TEST-B"),
        make_snapshot("TEST-C"),
    ])

    with pytest.raises(ValueError, match="population limit"):
        make_executor(repository, max_devices=2)._load_snapshots()


def test_all_repository_requests_are_bounded():
    repository = FakeRepository([
        make_snapshot("TEST-A"),
    ])

    make_executor(repository)._load_snapshots()

    assert all(limit == 200 for limit, cursor in repository.calls)





def test_execute_empty_population():
    executor = make_executor(FakeRepository([]))
    result = executor.execute(
        DashboardQuery(), principal=principal(),
    )
    assert result["devices"] == []
    assert result["summary"]["total_devices"] == 0


def test_execute_single_device():
    executor = make_executor(
        FakeRepository([make_snapshot("TEST-A")])
    )
    result = executor.execute(
        DashboardQuery(), principal=principal(),
    )
    assert result["summary"]["total_devices"] == 1
    assert result["devices"][0]["device_id"] == "TEST-A"


def test_shared_evaluation_timestamp():
    executor = make_executor(FakeRepository([
        make_snapshot("TEST-A"),
        make_snapshot("TEST-B"),
    ]))
    result = executor.execute(
        DashboardQuery(), principal=principal(),
    )
    assert len(result["devices"]) == 2
    assert all(
        d["evaluated_at"] == result["evaluated_at"]
        for d in result["devices"]
    )
    assert result["evaluated_at"].endswith("Z")




def test_execute_device_search():
    executor = make_executor(FakeRepository([
        make_snapshot("TEST-A"), make_snapshot("TEST-B"),
    ]))
    result = executor.execute(
        DashboardQuery(search="test-b"), principal=principal(),
    )
    assert result["summary"]["total_devices"] == 1
    assert result["devices"][0]["device_id"] == "TEST-B"


def test_execute_connectivity_filter():
    executor = make_executor(FakeRepository([
        make_snapshot("TEST-A"),
        DeviceSnapshot(identity=DeviceIdentity(device_id="TEST-B")),
    ]))
    result = executor.execute(
        DashboardQuery(filters={"connectivity": ["ONLINE"]}),
        principal=principal(),
    )
    assert result["summary"]["total_devices"] == 1
    assert result["devices"][0]["device_id"] == "TEST-A"


def test_execute_pagination():
    executor = make_executor(FakeRepository([
        make_snapshot(f"TEST-{i}") for i in range(5)
    ]))
    result = executor.execute(
        DashboardQuery(page=2, page_size=2), principal=principal(),
    )
    assert result["summary"]["total_devices"] == 5
    assert result["pagination"]["total_matching"] == 5
    assert [d["device_id"] for d in result["devices"]] == [
        "TEST-2", "TEST-3",
    ]


def test_execute_search_no_match():
    executor = make_executor(FakeRepository([make_snapshot()]))
    result = executor.execute(
        DashboardQuery(search="NOT-FOUND"), principal=principal(),
    )
    assert result["devices"] == []
    assert result["summary"]["total_devices"] == 0




@pytest.mark.parametrize("invalid_principal", [
    None,
    object(),
    SimpleNamespace(subject=None),
    SimpleNamespace(subject=""),
    SimpleNamespace(subject="   "),
    SimpleNamespace(subject=123),
    SimpleNamespace(subject=True),
])
def test_invalid_principal_denied(invalid_principal):
    repository = FakeRepository([make_snapshot()])
    executor = make_executor(repository)

    with pytest.raises(PermissionError):
        executor.execute(
            DashboardQuery(), principal=invalid_principal,
        )

    assert repository.calls == []


def test_invalid_query_rejected_before_repository_access():
    repository = FakeRepository([make_snapshot()])
    executor = make_executor(repository)

    with pytest.raises(TypeError, match="DashboardQuery required"):
        executor.execute({}, principal=principal())

    assert repository.calls == []




@pytest.mark.parametrize("gap", [0, -1, True, 1.5, "20", None])
def test_invalid_sample_gap_rejected(gap):
    with pytest.raises(ValueError, match="Positive sample gap"):
        RepositoryDashboardQueryExecutor(
            FakeRepository([]), max_sample_gap_seconds=gap,
        )


@pytest.mark.parametrize("limit", [0, -1, True, 1.5, "100", None])
def test_invalid_population_limit_rejected(limit):
    with pytest.raises(ValueError, match="Positive maximum"):
        make_executor(FakeRepository([]), max_devices=limit)


@pytest.mark.parametrize("repository", [
    None, object(), SimpleNamespace(list_snapshots=123),
])
def test_invalid_repository_rejected(repository):
    with pytest.raises(TypeError, match="DeviceRepository required"):
        make_executor(repository)


def test_constructor_does_not_read_repository():
    repository = FakeRepository([make_snapshot()])
    make_executor(repository)
    assert repository.calls == []

