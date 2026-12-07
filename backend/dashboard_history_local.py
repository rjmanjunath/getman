"""Local synthetic historical telemetry reads."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from backend.database_local import (
    require_local_environment,
)

from backend.dashboard_monitoring_v3_scope import (
    require_monitoring,
)

DEVICES = frozenset(
    f"DEMO-{n:03d}" for n in range(1, 6)
)

MAX_HOURS = 168
MAX_SAMPLES = 10080


def read_history(
    principal,
    engine,
    device_id,
    hours=24,
):
    require_local_environment()
    require_monitoring(principal)

    if device_id not in DEVICES:
        raise ValueError("Unknown demo device")

    if (
        type(hours) is not int
        or not 1 <= hours <= MAX_HOURS
    ):
        raise ValueError("Invalid history period")

    now = datetime.now(timezone.utc)

    start = now - timedelta(hours=hours)

    with engine.connect() as conn:

        identity = conn.execute(text(
            "SELECT DATABASE(), "
            "CURRENT_USER(), @@server_uuid"
        )).one()

        if tuple(identity) != (
            "data_logger",
            "getman_local_telemetry@127.0.0.1",
            "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
        ):
            raise RuntimeError(
                "Local history identity mismatch"
            )

        rows = conn.execute(
            text("""
                SELECT
                    recorded_at,
                    gas_level_raw,
                    tank_pressure_raw,
                    line_pressure_raw,
                    gas_detector_raw,
                    power_level
                FROM
                    getman_local_history.telemetry_samples
                WHERE device_id = :device_id
                AND recorded_at >= :start
                AND recorded_at <= :end
                ORDER BY recorded_at DESC
                LIMIT :limit
            """),
            {
                "device_id": device_id,
                "start": start.replace(tzinfo=None),
                "end": now.replace(tzinfo=None),
                "limit": MAX_SAMPLES + 1,
            },
        ).mappings().all()

    truncated = len(rows) > MAX_SAMPLES

    samples = []

    for row in reversed(rows[:MAX_SAMPLES]):

        samples.append({
            "recorded_at": row[
                "recorded_at"
            ].replace(
                tzinfo=timezone.utc
            ).isoformat(),

            "gas_level_percent": round(
                float(row["gas_level_raw"]) * 20,
                2,
            ),

            "tank_pressure_bar": round(
                float(row["tank_pressure_raw"]) * 4,
                3,
            ),

            "line_pressure_bar": round(
                float(row["line_pressure_raw"]) * 0.4,
                4,
            ),

            "gas_detector_raw": float(
                row["gas_detector_raw"]
            ),

            "power_level": row["power_level"],
        })

    return {
        "device_id": device_id,
        "source": "LOCAL_SIMULATION",
        "timezone": "UTC",
        "hours": hours,
        "count": len(samples),
        "truncated": truncated,
        "samples": samples,
    }
