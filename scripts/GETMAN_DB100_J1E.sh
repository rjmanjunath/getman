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

evidence = out / "schema-execution.Ni03i9cD"
if safe(Path.home() / "GETMAN_DB100_J1DC_CURRENT").decode().strip() != str(evidence):
    raise SystemExit("HOLD: Evidence pointer mismatch")
names = {"runtime_identity.tsv", "execution_results.tsv", "actual_tables.txt", "constraint_counts.tsv", "storage_engines.tsv", "runtime.log"}
seen = set()
for line in safe(evidence / "J1DC_SHA256SUMS").decode().splitlines():
    digest, name = line.split(maxsplit=1)
    if name not in names or name in seen or hashlib.sha256(safe(evidence / name)).hexdigest() != digest:
        raise SystemExit("HOLD: Execution evidence mismatch")
    seen.add(name)
if seen != names:
    raise SystemExit("HOLD: Incomplete evidence")
print("Previous execution evidence: 6/6 PASS")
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

RUN="$(mktemp -d "$OUT/schema-audit.XXXXXXXX")"

mkdir -m 700 "$RUN/client-home"

export RUN

echo "Execution evidence: $RUN"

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
    "--super-read-only=ON",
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

    if query("SELECT @@super_read_only;") != "1":
        raise RuntimeError("Read-only guard missing")
    identity_verified = True

    (run / "runtime_identity.tsv").write_text(
        identity + "\n"
    )

    print("Runtime identity: 8/8 PASS", flush=True)
    print("MySQL X plugin inactive: PASS", flush=True)
    print("Event scheduler disabled: PASS", flush=True)

    schemas = set(query("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA;").splitlines())
    if schemas != {"mysql", "information_schema", "performance_schema", "sys", db}:
        raise RuntimeError("Unexpected schema inventory")
    if query("SELECT @@foreign_key_checks, @@unique_checks;") != "1\t1":
        raise RuntimeError("Constraint checks disabled")
    reports = {
        "tables": "SELECT TABLE_NAME, ENGINE, TABLE_COLLATION FROM information_schema.TABLES WHERE TABLE_SCHEMA='getman_db100_test' AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME",
        "constraints": "SELECT TABLE_NAME, CONSTRAINT_NAME, CONSTRAINT_TYPE, ENFORCED FROM information_schema.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA='getman_db100_test' ORDER BY TABLE_NAME, CONSTRAINT_NAME",
        "checks": "SELECT t.TABLE_NAME,t.CONSTRAINT_NAME,c.CHECK_CLAUSE FROM information_schema.TABLE_CONSTRAINTS t JOIN information_schema.CHECK_CONSTRAINTS c ON c.CONSTRAINT_SCHEMA=t.CONSTRAINT_SCHEMA AND c.CONSTRAINT_NAME=t.CONSTRAINT_NAME WHERE t.TABLE_SCHEMA='getman_db100_test' AND t.CONSTRAINT_TYPE='CHECK' ORDER BY t.TABLE_NAME,t.CONSTRAINT_NAME",
        "foreign_keys": "SELECT TABLE_NAME,CONSTRAINT_NAME,ORDINAL_POSITION,COLUMN_NAME,REFERENCED_TABLE_SCHEMA,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA='getman_db100_test' AND REFERENCED_TABLE_NAME IS NOT NULL ORDER BY TABLE_NAME,CONSTRAINT_NAME,ORDINAL_POSITION",
        "referential_actions": "SELECT TABLE_NAME,CONSTRAINT_NAME,UPDATE_RULE,DELETE_RULE FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA='getman_db100_test' ORDER BY TABLE_NAME,CONSTRAINT_NAME",
        "indexes": "SELECT TABLE_NAME,INDEX_NAME,NON_UNIQUE,SEQ_IN_INDEX,COLUMN_NAME,EXPRESSION,IS_VISIBLE,SUB_PART,INDEX_TYPE FROM information_schema.STATISTICS WHERE TABLE_SCHEMA='getman_db100_test' ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX",
        "columns": "SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE,COLUMN_DEFAULT,EXTRA,GENERATION_EXPRESSION,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='getman_db100_test' ORDER BY TABLE_NAME,ORDINAL_POSITION",
    }
    data = {}
    for name, sql in reports.items():
        data[name] = query(sql, timeout=60)
        (run / (name + ".tsv")).write_text(data[name]+"\n")
    from collections import Counter
    tables = [x.split("\t") for x in data["tables"].splitlines()]
    expected = (package / "execution_tables.txt").read_text().splitlines()
    if sorted(x[0] for x in tables) != sorted(expected) or any(x[1] != "InnoDB" for x in tables):
        raise RuntimeError("Table or engine mismatch")
    constraints = [x.split("\t") for x in data["constraints"].splitlines()]
    counts = Counter(x[2] for x in constraints)
    if counts != {"CHECK":187,"FOREIGN KEY":160,"PRIMARY KEY":69,"UNIQUE":141}:
        raise RuntimeError("Constraint counts changed")
    if any(x[3] != "YES" for x in constraints if x[2] == "CHECK"):
        raise RuntimeError("Unenforced CHECK")
    if Counter(x[0] for x in constraints if x[2] == "PRIMARY KEY") != Counter(expected):
        raise RuntimeError("Primary key coverage mismatch")
    fk = [x.split("\t") for x in data["foreign_keys"].splitlines()]
    if any(x[4] != db or x[5] not in expected for x in fk):
        raise RuntimeError("External foreign key")
    if {(x[0],x[1]) for x in fk} != {(x[0],x[1]) for x in constraints if x[2]=="FOREIGN KEY"}:
        raise RuntimeError("Foreign key inventory mismatch")
    markers = {"uq_tap_single_final_success","fk_refund_successful_attempt","chk_refund_successful_attempt","uq_payout_protected_attempt","uq_nda_protected","uq_bja_protected","chk_ne_verified_active"}
    if not markers <= {x[1] for x in constraints}:
        raise RuntimeError("Missing critical constraint marker")
    for name in expected:
        ddl = query("SHOW CREATE TABLE `" + name + "`;", database=db)
        with (run / "show_create_tables.txt").open("a") as f:
            f.write(ddl + "\n\n")
    print("Tables: 69/69 PASS")
    print("Constraint counts: 557/557 PASS")
    print("Enforced CHECK constraints: 187/187 PASS")
    print("Foreign key scope: 160/160 PASS")
    print("Primary key coverage: 69/69 PASS")
    print("Critical constraint names: 7/7 PASS")
    print("Index entries:", len(data["indexes"].splitlines()))
    print("Column entries:", len(data["columns"].splitlines()))
    success = True
finally:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if proc is not None:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=60)
        if proc.returncode != 0:
            raise SystemExit("HOLD: Private server exit failure")
        for name in ("mysql.sock", "mysql.sock.lock", "mysql.pid"):
            if os.path.lexists(out / name):
                raise SystemExit("HOLD: Residual runtime artifact")
        print("Private shutdown: PASS")
    print("Audit evidence:", run)
if not success:
    raise SystemExit("HOLD: Audit incomplete")

PY
(cd "$RUN"; sha256sum runtime_identity.tsv runtime.log tables.tsv constraints.tsv checks.tsv foreign_keys.tsv referential_actions.tsv indexes.tsv columns.tsv show_create_tables.txt > J1E_SHA256SUMS; sha256sum -c J1E_SHA256SUMS)
echo "GETMAN J1E metadata audit: PASS"
echo "Application SQL writes: NONE"
echo "Production deployment: HOLD"
echo "MEDLYNK 2.0: OUTSIDE SCOPE"
