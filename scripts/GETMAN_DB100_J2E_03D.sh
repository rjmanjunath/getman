#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
export PATH="$HOME/getman/venv/bin:/usr/bin:/bin"
export PYTHONDONTWRITEBYTECODE=1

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

    Path.home() / "getman-db100-contract-guards-v2.3t6apd69/contract_guards.v2.candidate.sql": "8cfd65612cab505776b86f762a558cfcb04ad3d48255b2efb416bb1b20fb9cfb",
    Path.home() / "getman-db100-contract-guards-v2.3t6apd69/contract_guards.v2.rollback.sql": "63f1bb78e3cca76929b7c7eba81839c7afad63b7e7afcaf53e9d29fea94db05b",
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
python3 -c "import pymysql" || { echo "HOLD: PyMySQL unavailable in current interpreter; no installation attempted"; exit 1; }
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

RUN="$(mktemp -d "$OUT/notification-lease-test.XXXXXXXX")"

mkdir -m 700 "$RUN/client-home"

export RUN

echo "Execution evidence: $RUN"
echo "Notification lease: private runtime; reduced synthetic fixture; retained schema preserved"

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
    if schemas != {"mysql", "information_schema", "performance_schema", "sys", db, "getman_guard_rgjstiix"}:
        raise RuntimeError("Unexpected schema inventory")
    if query("SELECT @@foreign_key_checks, @@unique_checks;") != "1\t1":
        raise RuntimeError("Constraint checks disabled")
    # Preserve the audited schema; use a fresh disposable schema only.
    import re
    testdb = "getman_guard_" + run.name.rsplit(".",1)[-1].lower()
    if not re.fullmatch(r"getman_guard_[a-z0-9]{8}",testdb):
        raise RuntimeError("Invalid disposable schema name")
    base = Path.home()/"getman-db100-contract-guards-v2.3t6apd69"
    def verified(path,digest):
        if path.resolve()!=path or path.stat().st_uid!=os.getuid():
            raise RuntimeError("Unsafe source")
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:
            raise RuntimeError("Source changed")
        return data.decode()
    # Reduced synthetic fixture: actual InnoDB locks, not full-schema certification.
    query("SET GLOBAL super_read_only=OFF; SET GLOBAL read_only=OFF;")
    query("CREATE DATABASE `"+testdb+"` CHARACTER SET utf8mb4;")
    schema_created=True
    def q(sql): return query(sql,database=testdb)
    q("""
    CREATE TABLE tasks(id BIGINT PRIMARY KEY,status VARCHAR(40),task_type VARCHAR(40)) ENGINE=InnoDB;
    CREATE TABLE task_notification_outbox(id BIGINT PRIMARY KEY,task_id BIGINT,offer_generation BIGINT,generation_type VARCHAR(30),offer_id BIGINT,recipient_user_id BIGINT,status VARCHAR(30),expires_at DATETIME(6)) ENGINE=InnoDB;
    CREATE TABLE task_offer_generations(task_id BIGINT,offer_generation BIGINT,status VARCHAR(30),generation_type VARCHAR(30),PRIMARY KEY(task_id,offer_generation)) ENGINE=InnoDB;
    CREATE TABLE task_offers(id BIGINT PRIMARY KEY,status VARCHAR(30),expires_at DATETIME(6)) ENGINE=InnoDB;
    CREATE TABLE notification_endpoints(id BIGINT PRIMARY KEY,user_id BIGINT,endpoint_status VARCHAR(30),verified_at DATETIME(6)) ENGINE=InnoDB;
    CREATE TABLE notification_deliveries(id BIGINT PRIMARY KEY,outbox_id BIGINT,endpoint_id BIGINT,recipient_user_id BIGINT,delivery_status VARCHAR(30),fencing_version BIGINT UNSIGNED,lease_token BINARY(32),lease_expires_at DATETIME(6),expires_at DATETIME(6),next_attempt_at DATETIME(6),attempt_count INT,max_attempts INT) ENGINE=InnoDB;
    CREATE TABLE notification_delivery_attempts(id BIGINT PRIMARY KEY AUTO_INCREMENT,delivery_id BIGINT,attempt_status VARCHAR(30),fencing_version BIGINT UNSIGNED,INDEX(delivery_id)) ENGINE=InnoDB;
    INSERT INTO tasks VALUES(1,'OFFERED','GAS_FILLING');
    INSERT INTO task_notification_outbox VALUES(1,1,0,'INITIAL',1,1,'PENDING',UTC_TIMESTAMP(6)+INTERVAL 10 MINUTE);
    INSERT INTO task_offer_generations VALUES(1,0,'OPEN','INITIAL');
    INSERT INTO task_offers VALUES(1,'PENDING',UTC_TIMESTAMP(6)+INTERVAL 10 MINUTE);
    INSERT INTO notification_endpoints VALUES(1,1,'ACTIVE',UTC_TIMESTAMP(6));
    """)
    import sys, threading, concurrent.futures, pymysql
    source=Path.home()/"getman-db100-notification-adapter-regression.h3IwYAgA"
    for name,digest in {"lease_policy.py":"6eb041c3ddc675d93abf36c2339a63881bd9cdf5a954b0d0a6b7f49603d80cb0","lease_adapter.py":"389badfd1be9179a4591ca092c5271e02af0ca067ca9829b8d9585707cdeca50"}.items():
        (run/name).write_text(verified(source/name,digest))
    sys.path.insert(0,str(run))
    from lease_adapter import acquire, LeaseRejected
    def factory():
        c=pymysql.connect(unix_socket=str(out/'mysql.sock'),user='root',password='',database=testdb,autocommit=False,cursorclass=pymysql.cursors.DictCursor,connect_timeout=5,read_timeout=15,write_timeout=15)
        try:
            with c.cursor() as cur:
                cur.execute('SELECT @@server_uuid AS u, DATABASE() AS d, @@skip_networking AS n')
                if cur.fetchone()!={'u':os.environ['EXPECTED_UUID'],'d':testdb,'n':1}: raise RuntimeError('Connection identity mismatch')
                cur.execute('SET SESSION innodb_lock_wait_timeout=5')
            return c
        except BaseException:
            c.close(); raise
    def record(name):
        print('PASS:',name,flush=True)
        with (run/'writer_results.tsv').open('a') as f: f.write(name+'\tPASS\n')
    for i in range(1,7):
        q(f"INSERT INTO notification_deliveries VALUES({i},1,1,1,'PENDING',0,NULL,NULL,UTC_TIMESTAMP(6)+INTERVAL 5 MINUTE,UTC_TIMESTAMP(6),0,3)")
    a=acquire(factory,1)
    assert q('SELECT HEX(lease_token),fencing_version,attempt_count FROM notification_deliveries WHERE id=1')==a[1].hex().upper()+'\t1\t0'
    record('lease persistence')
    barrier=threading.Barrier(2)
    def worker():
        barrier.wait(timeout=10)
        try: acquire(factory,2); return 'OK'
        except LeaseRejected: return 'REJECT'
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        fs=[pool.submit(worker) for _ in range(2)]
        assert sorted(f.result(timeout=30) for f in fs)==['OK','REJECT']
    assert q('SELECT fencing_version FROM notification_deliveries WHERE id=2')=='1'
    record('concurrent acquisition')
    q('UPDATE notification_deliveries SET lease_expires_at=UTC_TIMESTAMP(6)-INTERVAL 1 SECOND WHERE id=1')
    b=acquire(factory,1); assert b[2]==2 and b[1]!=a[1]
    record('expired lease reclaim without protected attempt')
    for i,status in [(3,'OUTCOME_UNKNOWN'),(4,'SUCCEEDED'),(5,'RUNNING')]:
        q(f"INSERT INTO notification_delivery_attempts(delivery_id,attempt_status,fencing_version) VALUES({i},'{status}',1)")
        try: acquire(factory,i)
        except LeaseRejected: pass
        else: raise AssertionError('protected attempt accepted')
        assert q(f'SELECT fencing_version FROM notification_deliveries WHERE id={i}')=='0'
        record('protected '+status)
    q("UPDATE notification_endpoints SET endpoint_status='DISABLED' WHERE id=1")
    try: acquire(factory,6)
    except LeaseRejected: pass
    else: raise AssertionError('disabled endpoint accepted')
    assert q('SELECT fencing_version FROM notification_deliveries WHERE id=6')=='0'
    record('disabled endpoint no mutation')
    query("DROP DATABASE `"+testdb+"`;")
    schema_created=False
    if set(query("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA;").splitlines())!=schemas: raise RuntimeError('Schema inventory changed')
    query("SET GLOBAL super_read_only=ON;")
    print('Disposable schema removed; audited schema not targeted')
    success=True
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
    if schema_created:
        print("HOLD: Disposable schema retained for investigation:", testdb)
    print("Execution evidence:", run)
if not success:
    raise SystemExit("HOLD: Audit incomplete")

PY
(cd "$RUN"; sha256sum runtime_identity.tsv runtime.log writer_results.tsv lease_policy.py lease_adapter.py > J2E03D_SHA256SUMS; sha256sum -c J2E03D_SHA256SUMS)
echo 'Reduced fixture MySQL tests: 7/7 PASS; full schema integration PENDING'
echo 'Production HOLD; MEDLYNK 2.0 OUTSIDE SCOPE; provider calls NONE'
