"""Synthetic telemetry for local GETMAN development."""

import os
import stat
import time
import random
from pathlib import Path

import pymysql

EXPECTED = (
    "data_logger",
    "getman_local_simulator@127.0.0.1",
    "45a521e1-efd8-11f1-a8ef-00155da9fe2a",
)

DEVICES = tuple(f"DEMO-{i:03d}" for i in range(1, 6))

if os.environ.get("WSL_DISTRO_NAME") != "GETMAN-Ubuntu":
    raise SystemExit("STOP: Local WSL required")

path = Path.home() / ".config/getman-local/simulator.password"

fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)

with os.fdopen(fd) as f:
    info = os.fstat(f.fileno())
    if not stat.S_ISREG(info.st_mode):
        raise SystemExit("Invalid credential file")
    if info.st_uid != os.getuid():
        raise SystemExit("Invalid credential owner")
    if stat.S_IMODE(info.st_mode) != 0o600:
        raise SystemExit("Invalid credential permissions")
    password = f.read(257).strip()
    if not password or len(password) > 256:
        raise SystemExit("Invalid credential length")

conn = pymysql.connect(
    host="127.0.0.1",
    port=3306,
    user="getman_local_simulator",
    password=password,
    database="data_logger",
    autocommit=False,
    connect_timeout=5,
    read_timeout=10,
    write_timeout=10,
)

del password

try:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT DATABASE(), CURRENT_USER(), @@server_uuid"
        )

        if cur.fetchone() != EXPECTED:
            raise RuntimeError("Database identity mismatch")

    conn.rollback()

    print("LOCAL TELEMETRY SIMULATOR ONLINE", flush=True)
    print("Five synthetic devices; Ctrl+C to stop", flush=True)

    last_history = time.monotonic()

    while True:
        with conn.cursor() as cur:

            for device in DEVICES:
                cur.execute("""
                    SELECT gas_level
                    FROM device_log_current
                    WHERE device_id=%s
                """, (device,))

                row = cur.fetchone()

                if row is None:
                    raise RuntimeError("Missing dummy device")

                level = float(row[0])

                if not 0 <= level <= 5:
                    raise RuntimeError(
                        "Invalid raw gas reading"
                    )

                level = max(
                    0.0,
                    level - random.uniform(0.0005, 0.0015)
                )

                tank = random.uniform(8.3, 8.7) / 4
                line = random.uniform(4.1, 4.4)

                cur.execute("""
                    UPDATE device_log_current
                    SET gas_level=%s,
                        tank_pressure=%s,
                        line_pressure=%s,
                        gas_detector=4.000,
                        log_time=UTC_TIMESTAMP(),
                        low_gas=%s
                    WHERE device_id=%s
                """, (
                    round(level, 3),
                    round(tank, 3),
                    round(line, 3),
                    int(round(level, 3) < 1),
                    device,
                ))

                print(
                    f"{device}: Gas {level*20:.2f}% "
                    f"Tank {tank*4:.2f} bar "
                    f"Line {line*0.4:.3f} bar",
                    flush=True
                )

            save_history = (
                False  # Historical writes held pending unit review
            )

            if save_history:
                for device in DEVICES:
                    cur.execute("""
                        INSERT INTO device_log_historical
                        (
                         device_id,tank_pressure,line_pressure,
                         gas_level,gas_detector,
                         meter1,meter2,meter3,meter4,
                         log_time,solenoid,power_level,
                         gas_leak,low_gas,customer_name,
                         device_location,coordinates
                        )
                        SELECT
                         device_id,ROUND(tank_pressure),
                         ROUND(line_pressure),ROUND(gas_level),
                         ROUND(gas_detector),
                         meter1,meter2,meter3,meter4,
                         log_time,solenoid,power_level,
                         gas_leak,low_gas,customer_name,
                         device_location,coordinates
                        FROM device_log_current
                        WHERE device_id=%s
                    """, (device,))

        conn.commit()

        if save_history:
            last_history = time.monotonic()
            print("Historical telemetry saved", flush=True)

        print("-" * 50, flush=True)
        time.sleep(5)

except KeyboardInterrupt:
    conn.rollback()
    print("\nSimulator stopped")

except BaseException:
    conn.rollback()
    raise

finally:
    conn.close()
