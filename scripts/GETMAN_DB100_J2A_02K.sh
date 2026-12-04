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

RUN="$(mktemp -d "$OUT/contract-behavior-test.XXXXXXXX")"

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
    ddl=verified(package/"execution_candidate.sql","5cde892ba0c29840a0d80fd0e448bcf324d79403544134ebf967a94be4fee132")
    guards=verified(base/"contract_guards.v2.candidate.sql","8cfd65612cab505776b86f762a558cfcb04ad3d48255b2efb416bb1b20fb9cfb")
    rollback=verified(base/"contract_guards.v2.rollback.sql","63f1bb78e3cca76929b7c7eba81839c7afad63b7e7afcaf53e9d29fea94db05b")
    names=set(re.findall(r"CREATE TRIGGER (db100_[a-z_]+)",guards))
    if len(names)!=6 or set(re.findall(r"DROP TRIGGER IF EXISTS (db100_[a-z_]+)",rollback))!=names:
        raise RuntimeError("Trigger inventory mismatch")
    query("SET GLOBAL super_read_only=OFF; SET GLOBAL read_only=OFF;")
    query("CREATE DATABASE `"+testdb+"` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;")
    schema_created=True
    query(ddl,database=testdb,timeout=180)
    if query("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND ENGINE='InnoDB';",database=testdb)!="69":
        raise RuntimeError("Disposable schema table count mismatch")
    query(guards,database=testdb,timeout=60)
    inventory="SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE() ORDER BY TRIGGER_NAME;"
    actual=query(inventory,database=testdb)
    if set(actual.splitlines())!=names:
        raise RuntimeError("Trigger installation mismatch")
    (run/"installed_triggers.txt").write_text(actual+"\n")
    print("Trigger installation: 6/6 PASS")
    # Synthetic fixtures, confined to the disposable schema.
    def q(sql):
        return query(sql, database=testdb)
    q("""START TRANSACTION;
    INSERT INTO users(id,username,email,password_hash,full_name,status) VALUES(1,'synthetic','synthetic@example.invalid','NOT_A_PASSWORD','Synthetic','ACTIVE');
    INSERT INTO vendors(id,owner_user_id,business_name,status) VALUES(1,1,'Synthetic','APPROVED');
    INSERT INTO device_references(id,external_device_id) VALUES(1,'SYNTHETIC-ONLY');
    COMMIT;""")
    for i in range(1,5):
        basis = 'TARGET_PERCENTAGE' if i<=2 else 'CONTRACTED_QUANTITY'
        target, qty = ('80','NULL') if i<=2 else ('NULL','25')
        q(f"""START TRANSACTION;
        INSERT INTO auctions(id,device_reference_id,auction_type,status) VALUES({i},1,'GAS_FILLING','AWARDED');
        INSERT INTO auction_bids(id,auction_id,vendor_id,bid_amount,currency_code,status) VALUES({i},{i},1,100,'INR','SELECTED');
        INSERT INTO auction_awards(id,auction_id,winning_bid_id,winning_vendor_id,status,proposed_by_user_id,approved_by_user_id,decided_at) VALUES({i},{i},{i},1,'APPROVED',1,1,NOW(6));
        INSERT INTO auction_contract_snapshots(id,award_id,auction_id,vendor_id,winning_bid_id,task_type,completion_basis,target_percentage,contracted_quantity_kg,currency,agreed_bid_amount,pricing_terms,scope_terms,contract_sha256,frozen_by_user_id,frozen_at) VALUES({i},{i},{i},1,{i},'GAS_FILLING','{basis}',{target},{qty},'INR',100,JSON_OBJECT(),JSON_OBJECT(),UNHEX(SHA2('synthetic-{i}',256)),1,NOW(6));
        INSERT INTO tasks(id,auction_id,award_id,vendor_id,task_type,contract_snapshot_id) VALUES({i},{i},{i},1,'GAS_FILLING',{i});
        COMMIT;""")
    results=[]
    def record(name):
        results.append(name+'\tPASS')
        (run/'behavior_results.tsv').write_text('\n'.join(results)+'\n')
        print('PASS:',name,flush=True)
    def reject(name,sql,message):
        try:
            q('START TRANSACTION; '+sql+'; ROLLBACK;')
        except RuntimeError as e:
            if 'ERROR 1644 (45000)' not in str(e) or message not in str(e):
                raise RuntimeError('Unexpected rejection for '+name) from e
        else:
            raise RuntimeError('Expected rejection missing: '+name)
        record(name)
    def allow(name,sql,check,expected):
        q('START TRANSACTION; '+sql+'; COMMIT;')
        if q(check)!=expected:
            raise RuntimeError('Unexpected persisted result: '+name)
        record(name)
    def filling(i,basis,target,qty):
        return f"INSERT INTO gas_filling_contracts(task_id,vendor_id,completion_basis,target_percentage,contracted_quantity_kg,created_at,created_by_user_id) VALUES({i},1,'{basis}',{target},{qty},NOW(6),1)"
    reject('snapshot update','UPDATE auction_contract_snapshots SET agreed_bid_amount=101 WHERE id=1','Frozen contract cannot be updated')
    reject('snapshot delete','DELETE FROM auction_contract_snapshots WHERE id=1','Frozen contract cannot be deleted')
    allow('matching percentage',filling(1,'TARGET_PERCENTAGE','80','NULL'),'SELECT target_percentage FROM gas_filling_contracts WHERE task_id=1','80.0000')
    reject('conflicting percentage',filling(2,'TARGET_PERCENTAGE','81','NULL'),'Filling terms differ from frozen contract')
    allow('matching quantity',filling(3,'CONTRACTED_QUANTITY','NULL','25'),'SELECT contracted_quantity_kg FROM gas_filling_contracts WHERE task_id=3','25.000000')
    reject('conflicting quantity',filling(4,'CONTRACTED_QUANTITY','NULL','26'),'Filling terms differ from frozen contract')
    reject('filling terms update','UPDATE gas_filling_contracts SET target_percentage=81 WHERE task_id=1','Frozen filling terms cannot change')
    allow('filling status update',"UPDATE gas_filling_contracts SET contract_status='FULFILMENT_REVIEW' WHERE task_id=1",'SELECT contract_status FROM gas_filling_contracts WHERE task_id=1','FULFILMENT_REVIEW')
    reject('task snapshot relink','UPDATE tasks SET contract_snapshot_id=2 WHERE id=1','Task contract identity cannot change')
    reject('task auction identity','UPDATE tasks SET auction_id=2 WHERE id=1','Task contract identity cannot change')
    reject('filling contract delete','DELETE FROM gas_filling_contracts WHERE task_id=1','Filling contract history cannot be deleted')
    allow('task status update',"UPDATE tasks SET status='OFFERED' WHERE id=1",'SELECT status FROM tasks WHERE id=1','OFFERED')
    reject('transaction rollback on guard failure',"UPDATE tasks SET status='ASSIGNED' WHERE id=1; UPDATE auction_contract_snapshots SET agreed_bid_amount=102 WHERE id=1",'Frozen contract cannot be updated')
    if q("SELECT status FROM tasks WHERE id=1")!='OFFERED' or q('SELECT COUNT(*) FROM auction_contract_snapshots WHERE agreed_bid_amount=100')!='4' or q('SELECT COUNT(*) FROM gas_filling_contracts')!='2' or q('SELECT COUNT(*) FROM gas_filling_contracts WHERE task_id=1 AND target_percentage=80')!='1' or q('SELECT COUNT(*) FROM tasks WHERE id=1 AND auction_id=1 AND contract_snapshot_id=1')!='1':
        raise RuntimeError('Post-rejection preservation mismatch')
    record('post-rejection state preservation')
    print('Behavioral tests: 14/14 PASS')
    query(rollback,database=testdb)
    if query(inventory,database=testdb):
        raise RuntimeError("Trigger rollback incomplete")
    print("Trigger rollback: 6/6 PASS")
    query("DROP DATABASE `"+testdb+"`;")
    schema_created=False
    if set(query("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA;").splitlines())!=schemas:
        raise RuntimeError("Schema inventory changed")
    query("SET GLOBAL super_read_only=ON;")
    print("Disposable schema removed; audited schema not targeted")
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
    if schema_created:
        print("HOLD: Disposable schema retained for investigation:", testdb)
    print("Execution evidence:", run)
if not success:
    raise SystemExit("HOLD: Audit incomplete")

PY
(cd "$RUN"; sha256sum runtime_identity.tsv runtime.log installed_triggers.txt behavior_results.tsv > J2AK_SHA256SUMS; sha256sum -c J2AK_SHA256SUMS)
echo "Trigger installation and rollback: PASS; behavioral tests: 14/14 PASS"
echo "Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE"
echo "Evidence: $RUN"
