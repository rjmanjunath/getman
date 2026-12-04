"""GETMAN V1 - Offline field authorization registry.

Field registration does not grant access.
Unknown field paths must be denied.
"""

from types import MappingProxyType

# Explicit response paths and required application permissions.
_fields = {"device_id": frozenset({"DEVICE_ID_READ"})}

# Current and last-known readings require explicit permissions.
for group in ("current_measurements", "last_known_measurements"):
    for field, permission in (
        ("gas_percentage", "GAS_LEVEL_READ"),
        ("gas_detector_percentage", "GAS_DETECTOR_READ"),
        ("tank_pressure_bar", "TANK_PRESSURE_READ"),
        ("line_pressure_bar", "LINE_PRESSURE_READ"),
    ):
        _fields[f"{group}.{field}"] = frozenset({permission})

# Derived fields require every applicable dependency.
_connection = frozenset({
    "CONNECTIVITY_READ", "TELEMETRY_TIME_READ", "CONFIGURATION_READ",
})
_tank = _connection | {"GAS_LEVEL_READ", "THRESHOLD_READ"}
_line = _connection | {"LINE_PRESSURE_READ", "THRESHOLD_READ"}
_power = _connection | {"POWER_READ", "THRESHOLD_READ"}

_fields.update({
    "connectivity": _connection,
    "tank_level_status": _tank,
    "classification": _tank | {"CLASSIFICATION_READ"},
    "line_pressure_status": _line,
    "operation_status": _tank | _line,
    "power_status": _power,
    "system_status": _connection | _power,
    "current_gas_alarm": _connection | {
        "GAS_DETECTOR_READ", "THRESHOLD_READ", "GAS_ALARM_READ",
    },
})

# Protect telemetry timing and record availability.
_fields.update({
    "last_log_time": frozenset({"TELEMETRY_TIME_READ"}),
    "sample_age_seconds": frozenset({"TELEMETRY_TIME_READ"}),
    "freshness": _connection | {"TELEMETRY_AVAILABILITY_READ"},
    "telemetry_record_available": frozenset({
        "TELEMETRY_AVAILABILITY_READ",
    }),
    "configuration_available": frozenset({"CONFIGURATION_READ"}),
})

# State-derived observations require their underlying permissions.
_fields.update({
    "latched_gas_alarm": _fields["current_gas_alarm"] | {
        "DEVICE_STATE_READ", "TELEMETRY_AVAILABILITY_READ",
    },
    "high_level_duration_seconds": _fields["classification"] | {
        "DEVICE_STATE_READ", "TELEMETRY_AVAILABILITY_READ",
    },
})

# Protect indirect disclosure through measurement availability.
for _path in tuple(_fields):
    if _path.startswith("current_measurements."):
        _fields[_path] |= _fields["freshness"]
    elif _path.startswith("last_known_measurements."):
        _fields[_path] |= {
            "TELEMETRY_TIME_READ", "TELEMETRY_AVAILABILITY_READ",
        }

FIELD_PERMISSIONS = MappingProxyType(_fields)
del _fields


def get_field_permissions(path):
    """Return required permissions or None for unsupported paths."""
    if type(path) is not str:
        return None
    return FIELD_PERMISSIONS.get(path)
