"""GETMAN advanced dashboard query regression fixtures."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import pytest

from backend.integrations.data_logger.models import (
    DeviceIdentity, DeviceSnapshot,
    DeviceThresholds, RawTelemetry,
)
from services.device_monitoring_candidate import evaluate_monitoring
from services.device_dashboard_candidate import build_dashboard_response
from services.device_dashboard_query_candidate import (
    DashboardQuery,
    build_dashboard_query_response,
)

D = Decimal
NOW = datetime(
    2026, 11, 24, 12, 23, 22,
    tzinfo=timezone.utc,
)

def snapshot(
    device_id="TEST-B",
    gas="4.643",
    age=11,
    detector="0.436",
):
    return DeviceSnapshot(
        identity=DeviceIdentity(
            device_id=device_id,
            customer_name="PRIVATE-CUSTOMER-MARKER",
            device_location="PRIVATE-ADDRESS-MARKER",
            coordinates="PRIVATE-COORDINATES-MARKER",
            product_model="PRIVATE-MODEL-MARKER",
            firmware_version="PRIVATE-FIRMWARE-MARKER",
        ),
        telemetry=RawTelemetry(
            device_id=device_id,
            gas_level=D(gas),
            gas_detector=D(detector),
            tank_pressure=D("1.977"),
            line_pressure=D("2.002"),
            power_level=12,
            meter1="PRIVATE-METER-MARKER",
            log_time=NOW-timedelta(seconds=age),
        ),
        thresholds=DeviceThresholds(
            device_id=device_id,
            ang2_lower_limit=D("8800"),
            ang3_lower_limit=D("750"),
            ang5_lower_limit=D("1750"),
            ang6_lower_limit=D("8500"),
            http_post_interval=10,
        ),
    )

def change_telemetry(source, **updates):
    return source.model_copy(update={
        "telemetry": source.telemetry.model_copy(
            update=updates
        )
    })

def monitor(source=None, now=NOW, previous=None):
    return evaluate_monitoring(
        snapshot() if source is None else source,
        now=now,
        previous=previous,
        max_sample_gap_seconds=20,
    )

def population():
    sources = [
        snapshot("TEST-A", gas="0.872"),
        snapshot("TEST-B"),
        snapshot("TEST-C", gas="0.263", age=41),
        DeviceSnapshot(
            identity=DeviceIdentity(device_id="TEST-D")
        ),
        snapshot("TEST-E", gas="0.263"),
        change_telemetry(
            snapshot("TEST-F"), log_time=None
        ),
    ]
    return [monitor(source) for source in sources]

def dashboard(results=None, query=None, now=NOW):
    return build_dashboard_query_response(
        population() if results is None else results,
        DashboardQuery() if query is None else query,
        evaluated_at=now,
    )

def base_dashboard(results=None, now=NOW):
    return build_dashboard_response(
        population() if results is None else results,
        evaluated_at=now,
    )


def test_exact_device_search():
    result = dashboard(query=DashboardQuery(search="TEST-A"))
    assert result["pagination"]["total_matching"] == 1
    assert [d["device_id"] for d in result["devices"]] == ["TEST-A"]


def test_case_insensitive_device_search():
    result = dashboard(query=DashboardQuery(search="test-b"))
    assert result["pagination"]["total_matching"] == 1
    assert result["devices"][0]["device_id"] == "TEST-B"


def test_search_whitespace_normalization():
    query = DashboardQuery(search="  TEST-C  ")
    assert query.search == "test-c"
    result = dashboard(query=query)
    assert result["pagination"]["total_matching"] == 1
    assert result["devices"][0]["device_id"] == "TEST-C"


def test_search_no_match():
    result = dashboard(query=DashboardQuery(search="NOT-FOUND"))
    assert result["pagination"]["total_matching"] == 0
    assert result["devices"] == []


def test_search_matches_only_device_identity():
    result = dashboard(query=DashboardQuery(search="PRIVATE-CUSTOMER"))
    assert result["pagination"]["total_matching"] == 0


def test_connectivity_filter():
    base = base_dashboard()
    expected = base["devices"][0]["connectivity"]

    result = dashboard(query=DashboardQuery(
        filters={"connectivity": [expected]}
    ))

    assert result["pagination"]["total_matching"] >= 1
    assert all(
        d["connectivity"] == expected
        for d in result["devices"]
    )


def test_freshness_filter():
    base = base_dashboard()
    expected = base["devices"][0]["freshness"]

    result = dashboard(query=DashboardQuery(
        filters={"freshness": [expected]}
    ))

    assert result["pagination"]["total_matching"] >= 1
    assert all(
        d["freshness"] == expected
        for d in result["devices"]
    )


def test_combined_status_filters():
    base = base_dashboard()
    first = base["devices"][0]

    result = dashboard(query=DashboardQuery(
        filters={
            "connectivity": [first["connectivity"]],
            "freshness": [first["freshness"]],
        }
    ))

    assert result["pagination"]["total_matching"] >= 1
    assert all(
        d["connectivity"] == first["connectivity"]
        and d["freshness"] == first["freshness"]
        for d in result["devices"]
    )


def test_availability_filter():
    result = dashboard(query=DashboardQuery(
        filters={"telemetry_record_available": [True]}
    ))

    assert result["pagination"]["total_matching"] >= 1
    assert all(
        d["telemetry_record_available"] is True
        for d in result["devices"]
    )


def test_unsupported_filter_rejected():
    with pytest.raises(ValueError, match="Unsupported filter field"):
        DashboardQuery(filters={"unknown_status": ["ONLINE"]})


def test_invalid_status_filter_rejected():
    with pytest.raises(ValueError, match="Invalid status filter"):
        DashboardQuery(filters={"connectivity": ["INVALID"]})


def test_invalid_availability_filter_rejected():
    with pytest.raises(ValueError, match="Invalid availability filter"):
        DashboardQuery(
            filters={"telemetry_record_available": [1]}
        )


def test_empty_filter_values_rejected():
    with pytest.raises(ValueError, match="Empty filter values"):
        DashboardQuery(filters={"connectivity": []})


def test_non_mapping_filters_rejected():
    with pytest.raises(TypeError, match="Filters must be a mapping"):
        DashboardQuery(filters=["ONLINE"])



def test_sort_device_id_ascending():
    result = dashboard(query=DashboardQuery(
        sort_by="device_id",
        sort_direction="ASC",
    ))
    ids = [d["device_id"] for d in result["devices"]]
    assert ids == sorted(ids, key=str.casefold)


def test_sort_device_id_descending():
    result = dashboard(query=DashboardQuery(
        sort_by="device_id",
        sort_direction="DESC",
    ))
    ids = [d["device_id"] for d in result["devices"]]
    assert ids == sorted(ids, key=str.casefold, reverse=True)


def test_sort_connectivity_ascending():
    result = dashboard(query=DashboardQuery(
        sort_by="connectivity",
        sort_direction="ASC",
    ))
    values = [d["connectivity"] for d in result["devices"]]
    assert values == sorted(values)


def test_sort_classification_descending():
    result = dashboard(query=DashboardQuery(
        sort_by="classification",
        sort_direction="DESC",
    ))
    values = [d["classification"] for d in result["devices"]]
    assert values == sorted(values, reverse=True)


def test_missing_timestamps_sorted_last():
    result = dashboard(query=DashboardQuery(
        sort_by="last_log_time",
        sort_direction="ASC",
    ))
    values = [d["last_log_time"] for d in result["devices"]]
    present = [v for v in values if v is not None]
    missing = [v for v in values if v is None]

    assert present == sorted(present)
    assert missing
    assert all(v is None for v in values[len(present):])


def test_first_page():
    result = dashboard(query=DashboardQuery(
        page=1,
        page_size=2,
    ))
    pagination = result["pagination"]

    assert pagination["total_matching"] == 6
    assert pagination["total_pages"] == 3
    assert pagination["returned"] == 2
    assert pagination["has_previous"] is False
    assert pagination["has_next"] is True


def test_middle_page():
    result = dashboard(query=DashboardQuery(
        page=2,
        page_size=2,
    ))
    pagination = result["pagination"]

    assert pagination["returned"] == 2
    assert pagination["has_previous"] is True
    assert pagination["has_next"] is True


def test_last_page():
    result = dashboard(query=DashboardQuery(
        page=3,
        page_size=2,
    ))
    pagination = result["pagination"]

    assert pagination["returned"] == 2
    assert pagination["has_previous"] is True
    assert pagination["has_next"] is False


def test_page_beyond_last_page():
    result = dashboard(query=DashboardQuery(
        page=4,
        page_size=2,
    ))
    pagination = result["pagination"]

    assert pagination["total_matching"] == 6
    assert pagination["total_pages"] == 3
    assert pagination["returned"] == 0
    assert result["devices"] == []
    assert pagination["has_previous"] is True
    assert pagination["has_next"] is False


def test_page_size_limit():
    query = DashboardQuery(page_size=200)
    assert query.page_size == 200

    with pytest.raises(ValueError, match="Page size outside"):
        DashboardQuery(page_size=201)


def test_invalid_sort_field():
    with pytest.raises(ValueError, match="Unsupported sort field"):
        DashboardQuery(sort_by="customer_name")


def test_invalid_sort_direction():
    with pytest.raises(ValueError, match="Unsupported sort direction"):
        DashboardQuery(sort_direction="SIDEWAYS")


def test_invalid_page_number():
    with pytest.raises(ValueError, match="Page must be positive"):
        DashboardQuery(page=0)


def test_invalid_page_type():
    with pytest.raises(TypeError, match="Page must be an integer"):
        DashboardQuery(page=True)


def test_invalid_page_size_type():
    with pytest.raises(TypeError, match="Page size must be an integer"):
        DashboardQuery(page_size=True)


def test_summary_counts_cover_all_matching_devices():
    result = dashboard(query=DashboardQuery(
        page=1,
        page_size=2,
    ))

    summary = result["summary"]
    pagination = result["pagination"]

    assert summary["total_devices"] == 6
    assert pagination["total_matching"] == 6
    assert len(result["devices"]) == 2

    for field, counts in summary.items():
        if field != "total_devices":
            assert sum(counts.values()) == 6, field


def test_filtered_summary_not_limited_to_current_page():
    result = dashboard(query=DashboardQuery(
        filters={"connectivity": ["ONLINE"]},
        page=1,
        page_size=1,
    ))

    assert result["summary"]["total_devices"] == 3
    assert result["pagination"]["total_matching"] == 3
    assert len(result["devices"]) == 1



def test_strict_json_serialization():
    result = dashboard()
    encoded = json.dumps(result, allow_nan=False)
    assert json.loads(encoded) == result


def test_private_metadata_excluded():
    encoded = json.dumps(dashboard(), allow_nan=False)

    assert "PRIVATE-" not in encoded

    for field in (
        "customer_name",
        "device_location",
        "coordinates",
        "product_model",
        "firmware_version",
        "meter1",
        "power_level",
    ):
        assert json.dumps(field) not in encoded


def test_query_filters_are_immutable():
    query = DashboardQuery(
        filters={"connectivity": ["ONLINE"]}
    )

    with pytest.raises(TypeError):
        query.filters["freshness"] = frozenset(["CURRENT"])


def test_query_configuration_is_frozen():
    query = DashboardQuery(search="TEST-A")

    with pytest.raises((AttributeError, TypeError)):
        query.search = "TEST-B"


def test_original_filter_input_is_isolated():
    original = ["ONLINE"]

    query = DashboardQuery(
        filters={"connectivity": original}
    )

    original.append("OFFLINE")

    assert query.filters["connectivity"] == frozenset(["ONLINE"])


def test_search_length_limit():
    with pytest.raises(ValueError, match="Search exceeds maximum"):
        DashboardQuery(search="A" * 46)


def test_invalid_search_type():
    with pytest.raises(TypeError, match="Search must be a string"):
        DashboardQuery(search=123)


def test_invalid_sort_field_type():
    with pytest.raises(TypeError, match="Sort field must be a string"):
        DashboardQuery(sort_by=123)


def test_invalid_sort_direction_type():
    with pytest.raises(TypeError, match="Sort direction must be a string"):
        DashboardQuery(sort_direction=123)


def test_invalid_filter_field_type():
    with pytest.raises(TypeError, match="Filter field must be a string"):
        DashboardQuery(filters={1: ["ONLINE"]})


def test_filter_values_must_be_collection():
    with pytest.raises(TypeError, match="Filter values must be a collection"):
        DashboardQuery(
            filters={"connectivity": "ONLINE"}
        )


def test_boolean_not_accepted_as_page_number():
    with pytest.raises(TypeError, match="Page must be an integer"):
        DashboardQuery(page=True)


def test_boolean_not_accepted_as_page_size():
    with pytest.raises(TypeError, match="Page size must be an integer"):
        DashboardQuery(page_size=False)


def test_query_does_not_modify_source_population():
    items = population()
    original = [
        (item.device_id, item.status.connectivity)
        for item in items
    ]

    dashboard(
        results=items,
        query=DashboardQuery(
            search="TEST",
            sort_by="device_id",
            sort_direction="DESC",
        ),
    )

    after = [
        (item.device_id, item.status.connectivity)
        for item in items
    ]

    assert after == original


def test_empty_search_preserves_population():
    result = dashboard(query=DashboardQuery(search=""))

    assert result["pagination"]["total_matching"] == 6


