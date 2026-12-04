"""Offline authorization isolation tests for dashboard V2."""

from types import SimpleNamespace

import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity,
    DeviceSnapshot,
)
from backend.integrations.data_logger.repository import (
    RepositoryDataError,
    RepositoryUnavailable,
)
from services.device_dashboard_query_candidate import DashboardQuery
from services.device_dashboard_executor_v2_candidate import (
    ScopedRepositoryDashboardQueryExecutor,
)


class TrackingRepository:
    def __init__(self, snapshots=()):
        self.snapshots = {
            item.identity.device_id: item for item in snapshots
        }
        self.reads = []
        self.list_calls = 0

    def get_snapshot(self, device_id):
        self.reads.append(device_id)
        return self.snapshots.get(device_id)

    def list_snapshots(self, **kwargs):
        self.list_calls += 1
        raise AssertionError("Unrestricted repository listing")


class TrackingAuthorization:
    def __init__(self, scope):
        self.scope = scope
        self.calls = []

    def authorized_device_ids(self, *, principal):
        self.calls.append(principal)
        return self.scope



def make_snapshot(device_id):
    return DeviceSnapshot(
        identity=DeviceIdentity(device_id=device_id),
    )


def make_principal(subject="synthetic-user"):
    return SimpleNamespace(subject=subject)


@pytest.fixture
def repository():
    return TrackingRepository(
        make_snapshot(device_id)
        for device_id in ("TEST-A", "TEST-B", "TEST-C", "TEST-D")
    )


def make_executor(repository, authorization=None, *, max_devices=4):
    return ScopedRepositoryDashboardQueryExecutor(
        repository,
        authorization=authorization,
        max_devices=max_devices,
        max_sample_gap_seconds=20,
    )


def assert_no_reads(repository):
    assert repository.reads == []
    assert repository.list_calls == 0


def response_ids(response):
    return [item["device_id"] for item in response["devices"]]



def test_default_authorization_denies(repository):
    executor = make_executor(repository)
    with pytest.raises(PermissionError):
        executor.execute(DashboardQuery(), principal=make_principal())
    assert_no_reads(repository)


def test_explicit_authorization_denial(repository):
    auth = TrackingAuthorization(None)
    principal = make_principal()
    executor = make_executor(repository, auth)
    with pytest.raises(PermissionError):
        executor.execute(DashboardQuery(), principal=principal)
    assert auth.calls == [principal]
    assert_no_reads(repository)


@pytest.mark.parametrize("principal", [
    None, object(), make_principal(None),
    make_principal(""), make_principal("   "),
    make_principal(123), make_principal(True),
])
def test_invalid_principal_denied(repository, principal):
    auth = TrackingAuthorization(("TEST-A",))
    executor = make_executor(repository, auth)
    with pytest.raises(PermissionError):
        executor.execute(DashboardQuery(), principal=principal)
    assert auth.calls == []
    assert_no_reads(repository)


def test_invalid_query_rejected(repository):
    auth = TrackingAuthorization(("TEST-A",))
    executor = make_executor(repository, auth)
    with pytest.raises(TypeError):
        executor.execute({}, principal=make_principal())
    assert auth.calls == []
    assert_no_reads(repository)



@pytest.mark.parametrize("scope", [
    "TEST-A",
    ["TEST-A"],
    {"TEST-A": True},
    {"TEST-A"},
    frozenset({"TEST-A"}),
    123,
    True,
    ("TEST-A", "TEST-A"),
    ("TEST-A", ""),
    ("TEST-A", "   "),
    ("TEST-A", None),
    ("TEST-A", 123),
    ("TEST-A", True),
    ("TEST-A", b"TEST-B"),
    ("TEST-A", "X" * 46),
])
def test_malformed_scope_denied(repository, scope):
    auth = TrackingAuthorization(scope)
    principal = make_principal()
    executor = make_executor(repository, auth)
    with pytest.raises(PermissionError):
        executor.execute(DashboardQuery(), principal=principal)
    assert auth.calls == [principal]
    assert_no_reads(repository)


def test_population_limit_enforced_before_reads(repository):
    auth = TrackingAuthorization(("TEST-A", "TEST-B", "TEST-C"))
    executor = make_executor(repository, auth, max_devices=2)
    with pytest.raises(PermissionError):
        executor.execute(DashboardQuery(), principal=make_principal())
    assert len(auth.calls) == 1
    assert_no_reads(repository)



class TupleSubclass(tuple):
    pass


class StringSubclass(str):
    pass


@pytest.mark.parametrize("scope", [
    iter(("TEST-A",)),
    TupleSubclass(("TEST-A",)),
    ("TEST-A", StringSubclass("TEST-B")),
])
def test_noncanonical_scope_denied(repository, scope):
    auth = TrackingAuthorization(scope)
    executor = make_executor(repository, auth)
    with pytest.raises(PermissionError):
        executor.execute(DashboardQuery(), principal=make_principal())
    assert len(auth.calls) == 1
    assert_no_reads(repository)


@pytest.mark.parametrize("error_type", [
    RuntimeError, TimeoutError, PermissionError,
])
def test_resolver_failure_no_fallback(repository, error_type):
    auth = TrackingAuthorization(None)

    def fail(*, principal):
        auth.calls.append(principal)
        raise error_type("Synthetic authorization failure")

    auth.authorized_device_ids = fail
    executor = make_executor(repository, auth)
    principal = make_principal()
    with pytest.raises(error_type):
        executor.execute(DashboardQuery(), principal=principal)
    assert auth.calls == [principal]
    assert_no_reads(repository)



def test_authorized_empty_scope(repository):
    auth = TrackingAuthorization(())
    executor = make_executor(repository, auth)
    result = executor.execute(DashboardQuery(), principal=make_principal())
    assert response_ids(result) == []
    assert result["summary"]["total_devices"] == 0
    assert result["pagination"]["total_matching"] == 0
    assert len(auth.calls) == 1
    assert_no_reads(repository)


def test_restricted_population_isolation(repository):
    auth = TrackingAuthorization(("TEST-C", "TEST-A"))
    executor = make_executor(repository, auth)
    result = executor.execute(DashboardQuery(), principal=make_principal())
    assert repository.reads == ["TEST-A", "TEST-C"]
    assert repository.list_calls == 0
    assert response_ids(result) == ["TEST-A", "TEST-C"]
    assert result["summary"]["total_devices"] == 2
    assert result["pagination"]["total_matching"] == 2


def test_unauthorized_device_search(repository):
    auth = TrackingAuthorization(("TEST-A", "TEST-C"))
    executor = make_executor(repository, auth)
    result = executor.execute(
        DashboardQuery(search="TEST-B"),
        principal=make_principal(),
    )
    assert response_ids(result) == []
    assert result["summary"]["total_devices"] == 0
    assert result["pagination"]["total_matching"] == 0
    assert repository.reads == ["TEST-A", "TEST-C"]
    assert repository.list_calls == 0



def test_cross_principal_isolation(repository):
    principal_a = make_principal("synthetic-user-a")
    principal_b = make_principal("synthetic-user-b")
    auth = TrackingAuthorization(None)

    def resolve(*, principal):
        auth.calls.append(principal)
        return {
            "synthetic-user-a": ("TEST-A", "TEST-C"),
            "synthetic-user-b": ("TEST-B", "TEST-D"),
        }.get(principal.subject)

    auth.authorized_device_ids = resolve
    executor = make_executor(repository, auth)

    first = executor.execute(DashboardQuery(), principal=principal_a)
    second = executor.execute(DashboardQuery(), principal=principal_b)
    third = executor.execute(DashboardQuery(), principal=principal_a)

    assert response_ids(first) == ["TEST-A", "TEST-C"]
    assert response_ids(second) == ["TEST-B", "TEST-D"]
    assert response_ids(third) == ["TEST-A", "TEST-C"]

    for result in (first, second, third):
        assert result["summary"]["total_devices"] == 2
        assert result["pagination"]["total_matching"] == 2

    assert auth.calls == [principal_a, principal_b, principal_a]
    assert repository.reads == [
        "TEST-A", "TEST-C", "TEST-B", "TEST-D",
        "TEST-A", "TEST-C",
    ]
    assert repository.list_calls == 0



def test_permission_changes_between_requests(repository):
    principal = make_principal()
    auth = TrackingAuthorization(("TEST-A",))
    executor = make_executor(repository, auth)

    for scope, expected in (
        (("TEST-A",), ["TEST-A"]),
        (("TEST-A", "TEST-C"), ["TEST-A", "TEST-C"]),
        (("TEST-C",), ["TEST-C"]),
        ((), []),
    ):
        auth.scope = scope
        repository.reads.clear()
        result = executor.execute(
            DashboardQuery(), principal=principal,
        )
        assert response_ids(result) == expected
        assert repository.reads == expected
        assert result["summary"]["total_devices"] == len(expected)
        assert result["pagination"]["total_matching"] == len(expected)
        assert repository.list_calls == 0

    auth.scope = None
    repository.reads.clear()

    with pytest.raises(PermissionError):
        executor.execute(DashboardQuery(), principal=principal)

    assert_no_reads(repository)
    assert auth.calls == [principal] * 5



def test_missing_authorized_device(repository):
    auth = TrackingAuthorization(("TEST-A", "TEST-Z"))
    executor = make_executor(repository, auth)
    with pytest.raises(
        RepositoryDataError, match="Authorized device unavailable",
    ):
        executor.execute(DashboardQuery(), principal=make_principal())
    assert repository.reads == ["TEST-A", "TEST-Z"]
    assert repository.list_calls == 0


@pytest.mark.parametrize("invalid_snapshot", [
    {}, object(), "TEST-C", 123,
])
def test_invalid_snapshot_rejected(repository, invalid_snapshot):
    repository.snapshots["TEST-C"] = invalid_snapshot
    auth = TrackingAuthorization(("TEST-A", "TEST-C"))
    executor = make_executor(repository, auth)
    with pytest.raises(
        RepositoryDataError, match="Invalid device snapshot",
    ):
        executor.execute(DashboardQuery(), principal=make_principal())
    assert repository.reads == ["TEST-A", "TEST-C"]
    assert repository.list_calls == 0


def test_snapshot_identity_mismatch(repository):
    repository.snapshots["TEST-C"] = make_snapshot("TEST-D")
    auth = TrackingAuthorization(("TEST-A", "TEST-C"))
    executor = make_executor(repository, auth)
    with pytest.raises(
        RepositoryDataError, match="Snapshot identity mismatch",
    ):
        executor.execute(DashboardQuery(), principal=make_principal())
    assert repository.reads == ["TEST-A", "TEST-C"]
    assert repository.list_calls == 0



from backend.integrations.data_logger.models import (
    RawTelemetry,
    DeviceThresholds,
)


@pytest.mark.parametrize("field,record", [
    ("telemetry", RawTelemetry(device_id="TEST-D")),
    ("thresholds", DeviceThresholds(device_id="TEST-D")),
])
def test_nested_snapshot_identity_mismatch(
    repository, field, record,
):
    original = make_snapshot("TEST-C")
    forged = original.model_copy(update={field: record})

    assert forged.identity.device_id == "TEST-C"
    assert getattr(forged, field).device_id == "TEST-D"

    repository.snapshots["TEST-C"] = forged
    auth = TrackingAuthorization(("TEST-A", "TEST-C"))
    executor = make_executor(repository, auth)

    with pytest.raises(
        RepositoryDataError,
        match="Nested snapshot identity mismatch",
    ):
        executor.execute(DashboardQuery(), principal=make_principal())

    assert repository.reads == ["TEST-A", "TEST-C"]
    assert repository.list_calls == 0



import services.device_dashboard_executor_v2_candidate as v2_module


@pytest.mark.parametrize("failure", [
    "missing", "invalid", "mismatch", "exception",
])
def test_repository_failure_prevents_evaluation(
    repository, monkeypatch, failure,
):
    evaluations = []
    original_get = repository.get_snapshot

    def evaluate(*args, **kwargs):
        evaluations.append((args, kwargs))
        raise AssertionError("Premature telemetry evaluation")

    def retrieve(device_id):
        snapshot = original_get(device_id)
        if device_id == "TEST-C":
            if failure == "exception":
                raise RuntimeError("Synthetic repository failure")
            if failure == "missing":
                return None
            if failure == "invalid":
                return {}
            return make_snapshot("TEST-D")
        return snapshot

    monkeypatch.setattr(v2_module, "evaluate_monitoring", evaluate)
    monkeypatch.setattr(repository, "get_snapshot", retrieve)
    auth = TrackingAuthorization(("TEST-A", "TEST-C"))
    executor = make_executor(repository, auth)
    expected = RuntimeError if failure == "exception" else RepositoryDataError
    with pytest.raises(expected):
        executor.execute(DashboardQuery(), principal=make_principal())

    assert repository.reads == ["TEST-A", "TEST-C"]
    assert repository.list_calls == 0
    assert evaluations == []



@pytest.mark.parametrize("authorized_id", [
    "TEST-A", "test-a", " TEST-A", "TEST-A ", "*",
])
def test_exact_authorized_identifier(authorized_id):
    repository = TrackingRepository(
        make_snapshot(device_id)
        for device_id in (
            "TEST-A", "test-a", " TEST-A", "TEST-A ", "*",
        )
    )
    auth = TrackingAuthorization((authorized_id,))
    executor = make_executor(repository, auth)
    result = executor.execute(
        DashboardQuery(), principal=make_principal(),
    )
    assert repository.reads == [authorized_id]
    assert response_ids(result) == [authorized_id]
    assert result["summary"]["total_devices"] == 1
    assert result["pagination"]["total_matching"] == 1
    assert repository.list_calls == 0


def test_wildcard_does_not_expand(repository):
    auth = TrackingAuthorization(("*",))
    executor = make_executor(repository, auth)
    with pytest.raises(
        RepositoryDataError, match="Authorized device unavailable",
    ):
        executor.execute(DashboardQuery(), principal=make_principal())
    assert repository.reads == ["*"]
    assert repository.list_calls == 0



@pytest.mark.parametrize("field", [
    "max_devices", "max_sample_gap_seconds",
])
@pytest.mark.parametrize("invalid", [0, -1, True, 1.5, "4", None])
def test_invalid_executor_limits(repository, field, invalid):
    auth = TrackingAuthorization(("TEST-A",))
    options = dict(max_devices=4, max_sample_gap_seconds=20)
    options[field] = invalid
    with pytest.raises(ValueError):
        ScopedRepositoryDashboardQueryExecutor(
            repository, authorization=auth, **options,
        )
    assert auth.calls == []
    assert_no_reads(repository)


def test_population_limit_is_mandatory(repository):
    with pytest.raises(TypeError):
        ScopedRepositoryDashboardQueryExecutor(
            repository, max_sample_gap_seconds=20,
        )
    assert_no_reads(repository)


@pytest.mark.parametrize("invalid", [object(), SimpleNamespace(get_snapshot=1)])
def test_invalid_repository_interface(invalid):
    with pytest.raises(TypeError):
        make_executor(invalid)


@pytest.mark.parametrize("invalid", [
    object(), SimpleNamespace(authorized_device_ids=1),
])
def test_invalid_authorization_interface(repository, invalid):
    with pytest.raises(TypeError):
        make_executor(repository, invalid)
    assert_no_reads(repository)



from datetime import datetime, timedelta, timezone
from decimal import Decimal


def make_telemetry_snapshot(
    device_id, *, gas="4.643", age=2, now=None,
):
    if now is None:
        now = datetime.now(timezone.utc)
    return DeviceSnapshot(
        identity=DeviceIdentity(device_id=device_id),
        telemetry=RawTelemetry(
            device_id=device_id,
            gas_level=Decimal(gas),
            gas_detector=Decimal("0.436"),
            tank_pressure=Decimal("1.977"),
            line_pressure=Decimal("2.002"),
            power_level=12,
            log_time=now - timedelta(seconds=age),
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



@pytest.mark.parametrize(
    "gas,age,connectivity,classification,freshness", [
        ("4.643", 2, "ONLINE", "NORMAL", "CURRENT"),
        ("0.872", 2, "ONLINE", "LOW", "CURRENT"),
        ("0.263", 2, "ONLINE", "CRITICAL", "CURRENT"),
        ("4.643", 60, "OFFLINE", "UNKNOWN", "STALE"),
        (None, None, "UNKNOWN", "UNKNOWN", "MISSING"),
    ],
)
def test_authorized_monitoring_conditions(
    gas, age, connectivity, classification, freshness,
):
    snapshot = (
        make_snapshot("TEST-A") if gas is None
        else make_telemetry_snapshot("TEST-A", gas=gas, age=age)
    )
    repository = TrackingRepository((
        snapshot, make_telemetry_snapshot("TEST-B"),
    ))
    auth = TrackingAuthorization(("TEST-A",))
    executor = make_executor(repository, auth)
    result = executor.execute(
        DashboardQuery(), principal=make_principal(),
    )
    assert response_ids(result) == ["TEST-A"]
    device = result["devices"][0]
    assert device["connectivity"] == connectivity
    assert device["classification"] == classification
    assert device["freshness"] == freshness
    assert result["summary"]["total_devices"] == 1
    assert result["summary"]["connectivity"][connectivity] == 1
    assert result["summary"]["classification"][classification] == 1
    assert result["summary"]["freshness"][freshness] == 1
    assert repository.reads == ["TEST-A"]
    assert repository.list_calls == 0



def test_authorized_measurement_conversions():
    repository = TrackingRepository((
        make_telemetry_snapshot("TEST-A"),
        make_telemetry_snapshot("TEST-B", gas="0.263"),
    ))
    auth = TrackingAuthorization(("TEST-A",))
    result = make_executor(repository, auth).execute(
        DashboardQuery(), principal=make_principal(),
    )
    assert response_ids(result) == ["TEST-A"]
    device = result["devices"][0]
    measurements = device["current_measurements"]

    for field, value in (
        ("gas_percentage", "93"),
        ("tank_pressure_bar", "7.91"),
        ("line_pressure_bar", "0.8008"),
    ):
        reading = measurements[field]
        assert reading["quality"] == "VALID"
        assert Decimal(reading["value"]) == Decimal(value)

    detector = measurements["gas_detector_percentage"]
    assert detector["quality"] == "INVALID"
    assert detector["value"] is None
    assert device["last_known_measurements"] == measurements
    assert device["tank_level_status"] == "SAFE"
    assert device["line_pressure_status"] == "ALERT"
    assert device["operation_status"] == "ALERT"
    assert device["current_gas_alarm"] == "UNKNOWN"
    assert device["latched_gas_alarm"] == "UNKNOWN"
    assert device["power_status"] == "OK"
    assert device["system_status"] == "OK"
    assert repository.reads == ["TEST-A"]
    assert repository.list_calls == 0



@pytest.mark.parametrize("stale", [True, False])
def test_noncurrent_measurement_isolation(stale):
    snapshot = (
        make_telemetry_snapshot("TEST-A", age=60)
        if stale else make_snapshot("TEST-A")
    )
    repository = TrackingRepository((
        snapshot, make_telemetry_snapshot("TEST-B"),
    ))
    auth = TrackingAuthorization(("TEST-A",))
    result = make_executor(repository, auth).execute(
        DashboardQuery(), principal=make_principal(),
    )
    assert response_ids(result) == ["TEST-A"]
    device = result["devices"][0]
    assert device["current_measurements"] is None
    assert device["classification"] == "UNKNOWN"
    assert device["current_gas_alarm"] == "UNKNOWN"
    assert device["telemetry_record_available"] is stale

    if stale:
        assert device["freshness"] == "STALE"
        assert device["connectivity"] == "OFFLINE"
        reading = device["last_known_measurements"]["gas_percentage"]
        assert reading["quality"] == "VALID"
        assert Decimal(reading["value"]) == Decimal("93")
        assert device["sample_age_seconds"] >= 60
    else:
        assert device["freshness"] == "MISSING"
        assert device["connectivity"] == "UNKNOWN"
        assert device["last_known_measurements"] is None
        assert device["sample_age_seconds"] is None

    assert repository.reads == ["TEST-A"]
    assert repository.list_calls == 0



@pytest.mark.parametrize("filters,expected", [
    ({"classification": ["NORMAL"]}, ["TEST-A"]),
    ({"classification": ["LOW"]}, ["TEST-B"]),
    ({"classification": ["CRITICAL"]}, []),
    ({"connectivity": ["ONLINE"]}, ["TEST-A", "TEST-B"]),
    ({"connectivity": ["OFFLINE"]}, ["TEST-C"]),
    ({"classification": ["NORMAL", "LOW"]}, ["TEST-A", "TEST-B"]),
    ({"classification": ["NORMAL"], "connectivity": ["OFFLINE"]}, []),
])
def test_authorized_filter_isolation(filters, expected):
    repository = TrackingRepository((
        make_telemetry_snapshot("TEST-A"),
        make_telemetry_snapshot("TEST-B", gas="0.872"),
        make_telemetry_snapshot("TEST-C", age=60),
        make_telemetry_snapshot("TEST-D", gas="0.263"),
    ))
    auth = TrackingAuthorization(("TEST-A", "TEST-B", "TEST-C"))
    executor = make_executor(repository, auth)
    result = executor.execute(
        DashboardQuery(filters=filters),
        principal=make_principal(),
    )
    assert response_ids(result) == expected
    assert result["summary"]["total_devices"] == len(expected)
    assert result["pagination"]["total_matching"] == len(expected)
    assert result["summary"]["classification"]["CRITICAL"] == 0
    assert repository.reads == ["TEST-A", "TEST-B", "TEST-C"]
    assert repository.list_calls == 0
    assert len(auth.calls) == 1



@pytest.mark.parametrize("direction,page,expected", [
    ("ASC", 1, ["TEST-A", "TEST-C"]),
    ("ASC", 2, ["TEST-D"]),
    ("ASC", 3, []),
    ("DESC", 1, ["TEST-D", "TEST-C"]),
    ("DESC", 2, ["TEST-A"]),
    ("DESC", 3, []),
])
def test_authorized_sort_and_pagination(
    repository, direction, page, expected,
):
    auth = TrackingAuthorization(("TEST-D", "TEST-A", "TEST-C"))
    executor = make_executor(repository, auth)
    result = executor.execute(
        DashboardQuery(
            sort_by="device_id",
            sort_direction=direction,
            page=page,
            page_size=2,
        ),
        principal=make_principal(),
    )
    assert response_ids(result) == expected
    pagination = result["pagination"]
    assert pagination["page"] == page
    assert pagination["page_size"] == 2
    assert pagination["total_matching"] == 3
    assert pagination["total_pages"] == 2
    assert pagination["returned"] == len(expected)
    assert pagination["has_next"] is (page < 2)
    assert pagination["has_previous"] is (page > 1)
    assert result["summary"]["total_devices"] == 3
    assert repository.reads == ["TEST-A", "TEST-C", "TEST-D"]
    assert repository.list_calls == 0
    assert len(auth.calls) == 1



def test_shared_evaluation_after_retrieval(monkeypatch):
    fixed = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    repository = TrackingRepository((
        make_telemetry_snapshot("TEST-A", now=fixed),
        make_telemetry_snapshot("TEST-C", now=fixed),
    ))
    clock_calls = []
    evaluation_calls = []
    original_evaluate = v2_module.evaluate_monitoring

    class FixedClock:
        @staticmethod
        def now(tz):
            assert tz == timezone.utc
            assert repository.reads == ["TEST-A", "TEST-C"]
            clock_calls.append(tz)
            return fixed

    def evaluate(snapshot, **kwargs):
        assert repository.reads == ["TEST-A", "TEST-C"]
        assert kwargs["now"] == fixed
        assert kwargs["previous"] is None
        evaluation_calls.append(snapshot.identity.device_id)
        return original_evaluate(snapshot, **kwargs)

    monkeypatch.setattr(v2_module, "datetime", FixedClock)
    monkeypatch.setattr(v2_module, "evaluate_monitoring", evaluate)
    auth = TrackingAuthorization(("TEST-C", "TEST-A"))
    result = make_executor(repository, auth).execute(
        DashboardQuery(), principal=make_principal(),
    )
    assert clock_calls == [timezone.utc]
    assert evaluation_calls == ["TEST-A", "TEST-C"]
    assert result["evaluated_at"] == "2026-11-24T12:00:00Z"
    for device in result["devices"]:
        assert device["evaluated_at"] == result["evaluated_at"]
        assert device["sample_age_seconds"] == 2
    assert response_ids(result) == ["TEST-A", "TEST-C"]
    assert repository.list_calls == 0



import json


def test_authorized_response_privacy():
    snapshot = make_telemetry_snapshot("TEST-A")
    identity = snapshot.identity.model_copy(update={
        "customer_name": "PRIVATE-CUSTOMER",
        "device_location": "PRIVATE-ADDRESS",
        "coordinates": "PRIVATE-COORDINATES",
        "product_model": "PRIVATE-MODEL",
        "firmware_version": "PRIVATE-FIRMWARE",
    })
    telemetry = snapshot.telemetry.model_copy(
        update={"meter1": "PRIVATE-METER"},
    )
    snapshot = snapshot.model_copy(update={
        "identity": identity, "telemetry": telemetry,
    })
    repository = TrackingRepository((
        snapshot, make_telemetry_snapshot("PRIVATE-DEVICE"),
    ))
    auth = TrackingAuthorization(("TEST-A",))
    result = make_executor(repository, auth).execute(
        DashboardQuery(), principal=make_principal(),
    )
    payload = json.dumps(result, allow_nan=False)
    assert "PRIVATE-" not in payload
    for field in (
        "customer_name", "device_location", "coordinates",
        "product_model", "firmware_version", "meter1",
        "raw_value", "gas_level", "ang2_lower_limit",
        "ang3_lower_limit", "ang5_lower_limit",
        "ang6_lower_limit", "http_post_interval",
    ):
        assert json.dumps(field) not in payload
    assert response_ids(result) == ["TEST-A"]
    assert repository.reads == ["TEST-A"]
    assert repository.list_calls == 0

