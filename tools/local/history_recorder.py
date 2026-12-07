import os
import stat
import time
from pathlib import Path

import pymysql

UUID = "45a521e1-efd8-11f1-a8ef-00155da9fe2a"

USERNAME = "getman_local_history_writer"

DEVICES = tuple(
    f"DEMO-{n:03d}" for n in range(1, 6)
)

INTERVAL = 60
MAX_RUNTIME = 86400


def read_password():
    path = (
        Path.home()
        / ".config/getman-local"
        / "history-writer.password"
    )

    fd = os.open(
        path,
        os.O_RDONLY
        | os.O_NOFOLLOW
        | os.O_NONBLOCK,
    )

    with os.fdopen(fd, "r") as f:
        info = os.fstat(f.fileno())

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_size > 256
        ):
            raise RuntimeError(
                "Invalid credential file"
            )

        password = f.read(257).strip()

        if not password:
            raise RuntimeError(
                "Missing credential"
            )

        return password


def connect():
    conn = pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user=USERNAME,
        password=read_password(),
        database="getman_local_history",
        autocommit=False,
        connect_timeout=5,
        read_timeout=10,
        write_timeout=10,
        local_infile=False,
    )

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DATABASE(),"
                "CURRENT_USER(),@@server_uuid"
            )

            expected = (
                "getman_local_history",
                USERNAME + "@127.0.0.1",
                UUID,
            )

            if tuple(cur.fetchone()) != expected:
                raise RuntimeError(
                    "Database identity mismatch"
                )

        conn.rollback()
        return conn

    except BaseException:
        conn.close()
        raise


def record():
    conn = connect()

    try:
        with conn.cursor() as cur:
            placeholders = ",".join(
                ["%s"] * len(DEVICES)
            )

            cur.execute(
                f"""
                SELECT
                    device_id,
                    log_time,
                    gas_level,
                    tank_pressure,
                    line_pressure,
                    gas_detector,
                    power_level
                FROM data_logger.device_log_current
                WHERE device_id IN ({placeholders})
                AND TIMESTAMPDIFF(
                    SECOND,
                    log_time,
                    UTC_TIMESTAMP()
                ) BETWEEN 0 AND 20
                ORDER BY device_id
                """,
                DEVICES,
            )

            rows = cur.fetchall()

            inserted = 0
            duplicates = 0

            for row in rows:
                try:
                    cur.execute(
                        """
                        INSERT INTO telemetry_samples (
                            device_id,
                            recorded_at,
                            gas_level_raw,
                            tank_pressure_raw,
                            line_pressure_raw,
                            gas_detector_raw,
                            power_level
                        )
                        VALUES (%s,%s,%s,%s,%s,%s,%s)
                        """,
                        row,
                    )

                    inserted += 1

                except pymysql.err.IntegrityError as exc:
                    if exc.args[0] != 1062:
                        raise

                    duplicates += 1

        conn.commit()

        print(
            f"Fresh devices: {len(rows)} | "
            f"Recorded: {inserted} | "
            f"Duplicates: {duplicates}",
            flush=True,
        )

    except BaseException:
        conn.rollback()
        raise

    finally:
        conn.close()


def main():
    if os.environ.get(
        "WSL_DISTRO_NAME"
    ) != "GETMAN-Ubuntu":
        raise SystemExit(
            "STOP: Local WSL required"
        )

    print(
        "LOCAL HISTORY RECORDER ONLINE",
        flush=True,
    )

    started = time.monotonic()

    try:
        while (
            time.monotonic() - started
            < MAX_RUNTIME
        ):
            record()

            remaining = MAX_RUNTIME - (
                time.monotonic() - started
            )

            if remaining <= 0:
                break

            time.sleep(
                min(INTERVAL, remaining)
            )

    except KeyboardInterrupt:
        print("\nRecorder stopped safely")

    print("Historical recorder finished")


if __name__ == "__main__":
    main()
