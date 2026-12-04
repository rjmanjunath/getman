"""Permanent offline field registry regression tests."""

import pytest

from services.field_registry_candidate import (
    FIELD_PERMISSIONS, get_field_permissions,
)


@pytest.mark.parametrize("path", tuple(sorted(FIELD_PERMISSIONS)))
def test_registered_field(path):
    required = get_field_permissions(path)
    assert type(required) is frozenset and required
    assert all(type(code) is str and code.endswith("_READ")
               for code in required)


@pytest.mark.parametrize("path", (
    None, True, 1, [], {}, (), b"device_id", "", "*",
    "DEVICE_ID", " device_id", "device_id ",
    "device_id\n", "device_id\x00", "password", "private_key",
    "current_measurements", "last_known_measurements",
    "current_measurements.*", "last_known_measurements.*",
    "current_measurements.conversion_profile",
    "last_known_measurements.conversion_profile",
    "response_version", "evaluated_at", "customer_name",
    "firmware_version", "meter1", "raw_telemetry",
    "current_measurements.gas_percentage.value",
))
def test_unsupported_field(path):
    assert get_field_permissions(path) is None


# Independent expected dependency contract.
CONNECTION = {"CONNECTIVITY_READ", "TELEMETRY_TIME_READ",
              "CONFIGURATION_READ"}
TANK = CONNECTION | {"GAS_LEVEL_READ", "THRESHOLD_READ"}
LINE = CONNECTION | {"LINE_PRESSURE_READ", "THRESHOLD_READ"}
POWER = CONNECTION | {"POWER_READ", "THRESHOLD_READ"}


@pytest.mark.parametrize("path,required", (
    ("device_id", {"DEVICE_ID_READ"}),
    ("connectivity", CONNECTION),
    ("tank_level_status", TANK),
    ("classification", TANK | {"CLASSIFICATION_READ"}),
    ("line_pressure_status", LINE),
    ("operation_status", TANK | LINE),
    ("power_status", POWER),
    ("system_status", POWER),
    ("current_gas_alarm", CONNECTION | {
        "GAS_DETECTOR_READ", "THRESHOLD_READ", "GAS_ALARM_READ"}),
))
def test_exact_composite_dependencies(path, required):
    assert get_field_permissions(path) == frozenset(required)


# Independent measurement permission requirements.
TIMING = {"TELEMETRY_TIME_READ", "TELEMETRY_AVAILABILITY_READ"}


@pytest.mark.parametrize("field,code", (
    ("gas_percentage", "GAS_LEVEL_READ"),
    ("gas_detector_percentage", "GAS_DETECTOR_READ"),
    ("tank_pressure_bar", "TANK_PRESSURE_READ"),
    ("line_pressure_bar", "LINE_PRESSURE_READ"),
))
@pytest.mark.parametrize("group,dependencies", (
    ("current_measurements", TIMING | CONNECTION),
    ("last_known_measurements", TIMING),
))
def test_exact_measurement_dependencies(field, code, group, dependencies):
    path = f"{group}.{field}"
    assert get_field_permissions(path) == frozenset(dependencies | {code})


# Independent timing and state permission requirements.
STATE = {"DEVICE_STATE_READ", "TELEMETRY_AVAILABILITY_READ"}


@pytest.mark.parametrize("path,required", (
    ("last_log_time", {"TELEMETRY_TIME_READ"}),
    ("sample_age_seconds", {"TELEMETRY_TIME_READ"}),
    ("freshness", CONNECTION | TIMING),
    ("telemetry_record_available", {"TELEMETRY_AVAILABILITY_READ"}),
    ("configuration_available", {"CONFIGURATION_READ"}),
    ("latched_gas_alarm", CONNECTION | STATE | {
        "GAS_DETECTOR_READ", "THRESHOLD_READ", "GAS_ALARM_READ"}),
    ("high_level_duration_seconds", TANK | STATE | {
        "CLASSIFICATION_READ"}),
))
def test_exact_timing_state_dependencies(path, required):
    assert get_field_permissions(path) == frozenset(required)


def test_exact_registry_membership():
    expected = {
        "device_id", "connectivity", "classification", "freshness",
        "tank_level_status", "line_pressure_status", "operation_status",
        "current_gas_alarm", "latched_gas_alarm", "power_status",
        "system_status", "last_log_time", "sample_age_seconds",
        "telemetry_record_available", "configuration_available",
        "high_level_duration_seconds",
    }
    expected |= {
        f"{group}.{field}"
        for group in ("current_measurements", "last_known_measurements")
        for field in ("gas_percentage", "gas_detector_percentage",
                      "tank_pressure_bar", "line_pressure_bar")
    }
    assert len(expected) == 24
    assert set(FIELD_PERMISSIONS) == expected


def test_registry_rejects_mutation():
    with pytest.raises(TypeError):
        FIELD_PERMISSIONS["unknown"] = frozenset()


def test_permission_set_rejects_mutation():
    with pytest.raises(AttributeError):
        get_field_permissions("device_id").add("UNKNOWN_READ")
