#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

OUT="/var/tmp/getman-db100-j1.alUpVJVY"
PACKAGE="$HOME/getman-db100-execution01"
EXPECTED_UUID="a8018a0c-ea75-11f1-b71c-42010a800002"
DB="getman_db100_test"

export OUT PACKAGE EXPECTED_UUID DB

if [ "$(id -u)" -eq 0 ]; then
    echo "HOLD: Do not run as root"
    exit 1
fi

python3 - <<'PY'
import hashlib
import os
from pathlib import Path

out = Path(os.environ["OUT"])
package = Path(os.environ["PACKAGE"])

def safe(p):
    if any(x.is_symlink() for x in (p, *p.parents)):
        raise SystemExit("HOLD: Symlink detected")

    if not p.is_file():
        raise SystemExit("HOLD: Missing file: " + p.name)

    if p.stat().st_uid != os.getuid():
        raise SystemExit("HOLD: Ownership mismatch")

    return p.read_bytes()

for p in (out, out / "data", out / "tmp", package):
    if any(x.is_symlink() for x in (p, *p.parents)):
        raise SystemExit("HOLD: Unsafe directory")

    if not p.is_dir():
        raise SystemExit("HOLD: Missing directory")

    if p.stat().st_uid != os.getuid():
        raise SystemExit("HOLD: Ownership mismatch")

    if p.stat().st_mode & 0o077:
        raise SystemExit("HOLD: Unsafe permissions")

expected = {
    package / "execution_candidate.sql":
        "5cde892ba0c29840a0d80fd0e448bcf324d79403544134ebf967a94be4fee132",

    package / "execution_tables.txt":
        "f59f68490f480fa418959033ce4d453b839482b00e93ef6c5e4f34ad5a5347e1",

    package / "execution_statement_inventory.tsv":
        "6834264604c6328ed30dd7610f9232360ee55982e35eec6fc29246bdc7117192",

    out / "isolated_identity.txt":
        "ff3acda825f86d7255061e7079bdef14c1b464fc0a020c9013b09c64aa1c1aa5",
}

for p, digest in expected.items():
    if hashlib.sha256(safe(p)).hexdigest() != digest:
        raise SystemExit("HOLD: Integrity mismatch")

    print("PASS:", p.name)

pointer = safe(
    Path.home() / "GETMAN_DB100_J1_CURRENT"
).decode().strip()

if pointer != str(out):
    raise SystemExit("HOLD: Workspace pointer mismatch")

for name in (
    "mysql.sock",
    "mysql.sock.lock",
    "mysql.pid",
):
    p = out / name

    if p.exists() or p.is_symlink():
        raise SystemExit("HOLD: Runtime artifact present")

print("Execution package integrity: PASS")
print("Private workspace integrity: PASS")
PY

AVAILABLE_KB="$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)"
DISK_KB="$(df -Pk "$OUT" | awk 'END {print $4}')"

test "$AVAILABLE_KB" -ge 819200 || {
    echo "HOLD: Available RAM below 800 MiB"
    exit 1
}

test "$DISK_KB" -ge 3145728 || {
    echo "HOLD: Available disk below 3 GiB"
    exit 1
}

RUN="$(mktemp -d "$OUT/schema-execution.XXXXXXXX")"

mkdir -m 700 "$RUN/client-home"

export RUN

echo "Execution evidence: $RUN"

python3 - <<'PY'
import hashlib
import os
import re
from pathlib import Path

package = Path(os.environ["PACKAGE"])
run = Path(os.environ["RUN"])

sql = (package / "execution_candidate.sql").read_text()

inventory = (
    package / "execution_statement_inventory.tsv"
).read_text().splitlines()

statements = [
    x.strip() + ";"
    for x in sql.split(";")
    if x.strip()
]

if len(statements) != 131 or len(inventory) != 131:
    raise SystemExit("HOLD: Statement count mismatch")

directory = run / "statements"
directory.mkdir(mode=0o700)

for n, (statement, record) in enumerate(
    zip(statements, inventory), 1
):
    number, operation, table, digest = record.split("\t")

    if int(number) != n:
        raise SystemExit("HOLD: Statement ordering mismatch")

    actual = hashlib.sha256(
        statement.encode()
    ).hexdigest()

    if actual != digest:
        raise SystemExit(
            "HOLD: Statement digest mismatch: " + str(n)
        )

    match = re.match(
        r"^(CREATE|ALTER)\s+TABLE\s+"
        r"`?([A-Za-z_][A-Za-z0-9_]*)`?\s",
        statement,
        re.I,
    )

    if not match:
        raise SystemExit("HOLD: Unsupported DDL")

    if match.group(1).upper() != operation:
        raise SystemExit("HOLD: Operation mismatch")

    if match.group(2) != table:
        raise SystemExit("HOLD: Table mismatch")

    with (directory / f"{n:03d}.sql").open("x") as f:
        f.write(statement + "\n")

print("Individual statement integrity: 131/131 PASS")
PY

echo
echo "=== STARTING PRIVATE MYSQL ==="

python3 - <<'PY'
import hashlib
import os
import signal
import subprocess
import time
from pathlib import Path

out = Path(os.environ["OUT"])
run = Path(os.environ["RUN"])
package = Path(os.environ["PACKAGE"])
db = os.environ["DB"]

env = {
    "HOME": str(run / "client-home"),
    "MYSQL_TEST_LOGIN_FILE":
        str(run / "client-home/empty-login.cnf"),
    "PATH": "/usr/bin:/bin",
    "LANG": "C",
}

mysql = [
    "/usr/bin/mysql",
    "--no-defaults",
    "--protocol=SOCKET",
    "--socket=" + str(out / "mysql.sock"),
    "--host=localhost",
    "--user=root",
    "--skip-password",
    "--connect-timeout=5",
    "--local-infile=0",
    "--batch",
    "--raw",
    "--skip-column-names",
]

server = [
    "/usr/sbin/mysqld",
    "--no-defaults",
    "--basedir=/usr",
    "--datadir=" + str(out / "data"),
    "--tmpdir=" + str(out / "tmp"),
    "--socket=" + str(out / "mysql.sock"),
    "--pid-file=" + str(out / "mysql.pid"),
    "--log-error=" + str(run / "runtime.log"),
    "--skip-networking",
    "--mysqlx=OFF",
    "--skip-log-bin",
    "--event-scheduler=OFF",
    "--local-infile=OFF",
    "--secure-file-priv=NULL",
    "--innodb-buffer-pool-size=64M",
    "--innodb-redo-log-capacity=64M",
    "--performance-schema=OFF",
    "--max-connections=8",
    "--table-open-cache=128",
    "--table-definition-cache=400",
    "--thread-cache-size=0",
    "--tmp-table-size=8M",
    "--max-heap-table-size=8M",
]

def interrupted(signum, frame):
    raise SystemExit("HOLD: Execution interrupted")

signal.signal(signal.SIGTERM, interrupted)
signal.signal(signal.SIGINT, interrupted)

def query(sql, database=None, timeout=30):
    command = mysql.copy()

    if database:
        command.append("--database=" + database)

    result = subprocess.run(
        command,
        input=sql,
        text=True,
        capture_output=True,
        env=env,
        timeout=timeout,
    )

    with (run / "client.stderr").open("a") as f:
        f.write(result.stderr)

    if result.returncode:
        raise RuntimeError(result.stderr.strip())

    return result.stdout.strip()

proc = None
completed = 0
identity_verified = False
schema_created = False
success = False

try:
    with (run / "runtime.stdout").open("x") as log:
        proc = subprocess.Popen(
            server,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
        )

    print("Private PID:", proc.pid, flush=True)

    ready = False

    for _ in range(60):
        if proc.poll() is not None:
            raise RuntimeError("Private server exited")

        socket = out / "mysql.sock"
        pidfile = out / "mysql.pid"

        if (
            socket.is_socket()
            and not socket.is_symlink()
            and pidfile.is_file()
            and not pidfile.is_symlink()
            and pidfile.read_text().strip() == str(proc.pid)
        ):
            ready = True
            break

        time.sleep(1)

    if not ready:
        raise RuntimeError("Private startup timeout")

    connected = False

    for _ in range(15):
        try:
            if query("SELECT 1;", timeout=10) == "1":
                connected = True
                break
        except RuntimeError:
            time.sleep(1)

    if not connected:
        raise RuntimeError("Private connection failed")

    identity = query("""
        SELECT
            @@server_uuid,
            @@datadir,
            @@socket,
            @@skip_networking,
            @@version,
            @@log_bin,
            @@max_connections,
            @@local_infile;
    """)

    fields = identity.split("\t")

    if len(fields) != 8:
        raise RuntimeError("Invalid runtime identity")

    checks = [
        fields[0] == os.environ["EXPECTED_UUID"],
        Path(fields[1]) == out / "data",
        Path(fields[2]) == out / "mysql.sock",
        fields[3] == "1",
        fields[4].startswith("8.0.46"),
        fields[5] == "0",
        fields[6] == "8",
        fields[7] == "0",
    ]

    if not all(checks):
        raise RuntimeError("Runtime identity mismatch")

    x_active = query("""
        SELECT COUNT(*)
        FROM information_schema.PLUGINS
        WHERE LOWER(PLUGIN_NAME) = 'mysqlx'
          AND PLUGIN_STATUS = 'ACTIVE';
    """)

    if x_active != "0":
        raise RuntimeError("MySQL X plugin active")

    if query("SELECT @@event_scheduler;") != "OFF":
        raise RuntimeError("Event scheduler not disabled")

    identity_verified = True

    (run / "runtime_identity.tsv").write_text(
        identity + "\n"
    )

    print("Runtime identity: 8/8 PASS", flush=True)
    print("MySQL X plugin inactive: PASS", flush=True)
    print("Event scheduler disabled: PASS", flush=True)

    schemas = set(query("""
        SELECT SCHEMA_NAME
        FROM information_schema.SCHEMATA;
    """).splitlines())

    if schemas != {
        "mysql",
        "information_schema",
        "performance_schema",
        "sys",
    }:
        raise RuntimeError(
            "Unexpected application schema; no retry permitted"
        )

    print("Empty private instance: PASS", flush=True)

    query("""
        CREATE DATABASE `getman_db100_test`
        CHARACTER SET utf8mb4
        COLLATE utf8mb4_0900_ai_ci;
    """)

    schema_created = True

    print("Private test schema created", flush=True)

    inventory = (
        package / "execution_statement_inventory.tsv"
    ).read_text().splitlines()

    print()
    print("=== EXECUTING 131 DDL STATEMENTS ===")

    with (run / "execution_results.tsv").open("x") as results:

        for n, record in enumerate(inventory, 1):
            number, operation, table, digest = record.split("\t")

            p = run / "statements" / f"{n:03d}.sql"
            statement = p.read_text().strip()

            if hashlib.sha256(
                statement.encode()
            ).hexdigest() != digest:
                raise RuntimeError("Statement integrity changed")

            if proc.poll() is not None:
                raise RuntimeError("Private server exited")

            try:
                query(
                    statement,
                    database=db,
                    timeout=60,
                )

            except Exception as exc:
                results.write(
                    f"{n:03d}\t{operation}\t{table}\tFAILED\n"
                )
                results.flush()

                (run / "failed_statement.sql").write_text(
                    statement + "\n"
                )

                (run / "failed_statement_error.txt").write_text(
                    str(exc) + "\n"
                )

                print(
                    f"FAILED {n:03d}/131 "
                    f"{operation} {table}",
                    flush=True,
                )

                print(str(exc), flush=True)

                raise

            completed += 1

            results.write(
                f"{n:03d}\t{operation}\t{table}\tPASS\n"
            )
            results.flush()

            print(
                f"PASS {n:03d}/131 {operation} {table}",
                flush=True,
            )

    actual_tables = query("""
        SELECT TABLE_NAME
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = 'getman_db100_test'
          AND TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_NAME;
    """).splitlines()

    expected_tables = (
        package / "execution_tables.txt"
    ).read_text().splitlines()

    (run / "actual_tables.txt").write_text(
        "\n".join(actual_tables) + "\n"
    )

    if set(actual_tables) != set(expected_tables):
        raise RuntimeError("Actual table inventory mismatch")

    if len(actual_tables) != 69:
        raise RuntimeError("Actual table count mismatch")

    print()
    print("DDL statements executed: 131/131 PASS")
    print("Actual database tables: 69/69 PASS")

    counts = query("""
        SELECT CONSTRAINT_TYPE, COUNT(*)
        FROM information_schema.TABLE_CONSTRAINTS
        WHERE TABLE_SCHEMA = 'getman_db100_test'
        GROUP BY CONSTRAINT_TYPE
        ORDER BY CONSTRAINT_TYPE;
    """)

    (run / "constraint_counts.tsv").write_text(
        counts + "\n"
    )

    print()
    print("=== ACTUAL CONSTRAINT COUNTS ===")
    print(counts)

    engines = query("""
        SELECT ENGINE, COUNT(*)
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = 'getman_db100_test'
          AND TABLE_TYPE = 'BASE TABLE'
        GROUP BY ENGINE;
    """)

    (run / "storage_engines.tsv").write_text(
        engines + "\n"
    )

    print()
    print("=== STORAGE ENGINES ===")
    print(engines)

    if engines != "InnoDB\t69":
        raise RuntimeError("Unexpected storage engine")

    success = True

except BaseException as exc:
    print()
    print("HOLD:", str(exc))
    print("Confirmed DDL successes:", completed, "/131")

    if (
        identity_verified
        and schema_created
        and proc is not None
        and proc.poll() is None
    ):
        try:
            partial = query("""
                SELECT TABLE_NAME
                FROM information_schema.TABLES
                WHERE TABLE_SCHEMA = 'getman_db100_test'
                ORDER BY TABLE_NAME;
            """)

            (run / "partial_tables.txt").write_text(
                partial + "\n"
            )

            print(
                "Partial tables:",
                len(partial.splitlines()),
            )

        except Exception as inventory_error:
            print("Partial inventory unavailable:", inventory_error)

    raise

finally:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)

    if proc is not None:
        if proc.poll() is None:
            print("Stopping private MySQL...", flush=True)
            proc.terminate()

            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                raise SystemExit(
                    "HOLD: Private shutdown timeout; "
                    f"review PID {proc.pid}"
                )

        if proc.returncode != 0:
            raise SystemExit(
                "HOLD: Private process exit code "
                + str(proc.returncode)
            )

        for name in (
            "mysql.sock",
            "mysql.sock.lock",
            "mysql.pid",
        ):
            p = out / name

            if p.exists() or p.is_symlink():
                raise SystemExit(
                    "HOLD: Residual runtime artifact"
                )

        print("Private MySQL shutdown: PASS")

    print("Execution evidence preserved:", run)

    if not success:
        print("Partial database preserved")
        print("Do not rerun against the partial schema")

if success:
    print("Schema execution: PASS")
PY

python3 - <<'PY'
import hashlib
import os
from pathlib import Path

run = Path(os.environ["RUN"])

names = (
    "runtime_identity.tsv",
    "execution_results.tsv",
    "actual_tables.txt",
    "constraint_counts.tsv",
    "storage_engines.tsv",
    "runtime.log",
)

manifest = []

for name in names:
    p = run / name

    if p.is_symlink() or not p.is_file():
        raise SystemExit("HOLD: Missing evidence")

    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    manifest.append(f"{digest}  {name}")

with (run / "J1DC_SHA256SUMS").open("x") as f:
    f.write("\n".join(manifest) + "\n")

print("Execution evidence artifacts: 6")
PY

(
    cd "$RUN"
    sha256sum -c J1DC_SHA256SUMS
)

(
    set -o noclobber
    printf '%s\n' "$RUN" \
        > "$HOME/GETMAN_DB100_J1DC_CURRENT"
)

echo
echo "========================================"
echo "GETMAN DB100-J.1D-C CHECKPOINT"
echo "========================================"
echo "Actual DDL execution: 131/131 PASS"
echo "Actual database tables: 69/69 PASS"
echo "Storage engine: InnoDB"
echo "Execution evidence integrity: 6/6 PASS"
echo "Private schema: getman_db100_test"
echo "Private MySQL shutdown: PASS"
echo "Execution evidence: $RUN"
echo "Existing MySQL connections: NONE"
echo "Existing migrations modified: NO"
echo "AppArmor changes: NONE"
echo "GASMAN changes: NONE"
echo "MEDLYNK 2.0: OUTSIDE SCOPE"
echo "Datalogger changes: NONE"
echo "PM2 changes: NONE"
echo "Production deployment: HOLD"
