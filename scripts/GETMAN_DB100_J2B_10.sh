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

RUN="$(mktemp -d "$OUT/approval-reconcile-test.XXXXXXXX")"

mkdir -m 700 "$RUN/client-home"

export RUN

echo "Execution evidence: $RUN"
echo "R1: READ COMMITTED; bounded confirmed-deadlock retry; retained schema preserved"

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
    # Test-only adapters; never load an application or production configuration.
    import sys, importlib.util, json, threading, concurrent.futures
    from decimal import Decimal
    source=Path.home()/"getman-db100-contract-writer.4l_zjobo"
    hashes={"contract_writer.py":"49edf7fc4d58fd600d93e9fcca1568a9dfbbbce637519a81355f587104736c95","contract_repository.py":"9e792b2b204c8b6e58800b44d5fd7f340247ba4eac8a422bf2df303bcd5815ec","validator.py":"62a0eceac3a8d543c96ee988ebbc535f71cabacd8ded79c30994403cccaa46e5","transaction_v2.py":"376b1dcec4443c72187b5fceb255b1ef7d219f8d085740263872fe371ae87250"}
    for name,digest in hashes.items():
        (run/name).write_text(verified(source/name,digest))
    sys.path.insert(0,str(run))
    sys.dont_write_bytecode=True
    import pymysql
    # Versioned retry adapter: only server-confirmed deadlock victims, never uncertain commits.
    retry_source = """import time
import pymysql
from contract_writer import create as create_once

def create(*args, **kwargs):
    for attempt in range(3):
        try:
            return create_once(*args, **kwargs)
        except pymysql.err.OperationalError as exc:
            if not exc.args or exc.args[0] != 1213 or getattr(exc, '__notes__', None) or attempt == 2:
                raise
            print('Confirmed deadlock victim; retrying whole transaction', flush=True)
            time.sleep(0.05 * (attempt + 1))
"""
    (run/'contract_writer_retry_v2.py').write_text(retry_source)
    from contract_writer_retry_v2 import create
    def factory():
        c=pymysql.connect(unix_socket=str(out/'mysql.sock'),user='root',password='',database=testdb,autocommit=False,cursorclass=pymysql.cursors.DictCursor,connect_timeout=5,read_timeout=15,write_timeout=15)
        try:
            with c.cursor() as cur:
                cur.execute('SELECT @@server_uuid AS u, DATABASE() AS d, @@skip_networking AS n')
                if cur.fetchone()!={'u':os.environ['EXPECTED_UUID'],'d':testdb,'n':1}: raise RuntimeError('Connection identity mismatch')
                cur.execute('SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED')
                cur.execute('SET SESSION innodb_lock_wait_timeout=5')
            return c
        except BaseException:
            c.close();raise
    def q(sql): return query(sql,database=testdb)
    q("INSERT INTO users(id,username,email,password_hash,full_name,status) VALUES(1,'synthetic','synthetic@example.invalid','NOT_A_PASSWORD','Synthetic','ACTIVE'); INSERT INTO vendors(id,owner_user_id,business_name,status) VALUES(1,1,'Synthetic','APPROVED');")
    for i in range(1,9):
        q(f"INSERT INTO device_references(id,external_device_id) VALUES({i},'SYNTHETIC-{i}');")
    for i,device,kind in [(i,i,'SERVICE') for i in range(1,9)]:
        q(f"INSERT INTO auctions(id,device_reference_id,auction_type,status) VALUES({i},{device},'{kind}','AWARDED'); INSERT INTO auction_bids(id,auction_id,vendor_id,bid_amount,currency_code,status) VALUES({i},{i},1,100,'INR','SELECTED'); INSERT INTO auction_awards(id,auction_id,winning_bid_id,winning_vendor_id,status,proposed_by_user_id,approved_by_user_id,decided_at) VALUES({i},{i},{i},1,'APPROVED',1,1,NOW(6));")
    def terms(c,a,w,b):
        return dict(task_type='SERVICE',currency=b['currency_code'],agreed_bid_amount=b['bid_amount'],completion_basis='SERVICE_SCOPE',target_percentage=None,contracted_quantity_kg=None,pricing_terms={'synthetic':True},scope_terms={'service_description':'Synthetic inspection'})
    def call(i):
        return create(factory,i,i,1,terms,lambda *args:True,lambda *args:f'TEST-20261127-{i:06d}')
    (run/'final_approval.py').write_text(verified(Path.home()/'getman-db100-evidence.1rU3S7FK/final_approval.py','af2c6ab85fbf816e46ff5014c3a01d00be2957ff5b53db0cf93068680f047c09'))
    from final_approval import finalize, Rejected
    q("INSERT INTO roles(id,code) VALUES(1,'ADMIN'); INSERT INTO user_roles VALUES(1,1); INSERT INTO auth_user_revisions(user_id) VALUES(1); INSERT INTO auth_sessions(session_id,user_id,issued_at,expires_at,last_activity_at,authorization_revision) VALUES('synthetic-session',1,UTC_TIMESTAMP(6),UTC_TIMESTAMP(6)+INTERVAL 1 HOUR,UTC_TIMESTAMP(6),1);")
    tasks={}
    for i in range(1,9):
        call(i)
        t=int(q(f'SELECT id FROM tasks WHERE auction_id={i}')); tasks[i]=t
        q(f"UPDATE tasks SET status='AWAITING_FINAL_APPROVAL' WHERE id={t}; INSERT INTO task_evidence_snapshots(id,task_id,revision_number,evidence_sha256,created_by_user_id,created_at) VALUES({i},{t},1,UNHEX(REPEAT('ab',32)),1,UTC_TIMESTAMP(6));")
        if True:
            q(f"INSERT INTO task_approvals(task_id,snapshot_id,vendor_id,approval_stage,decision,actor_user_id,request_id,request_fingerprint,decided_at) VALUES({t},{i},1,'VENDOR','APPROVED',1,'vendor-{i}',UNHEX(REPEAT('cd',32)),UTC_TIMESTAMP(6));")
        if True:q(f"UPDATE service_task_details SET service_status='EVIDENCE_REVIEW' WHERE task_id={t};")
    (run/'evidence.py').write_text(verified(Path.home()/'getman-db100-evidence-v2.7etxjULt/evidence.py','dbbc876aec033353e2752b93de0e901e87ec83f6a2c986456a73c38fe21f433d'))
    from evidence import adapter,fingerprint
    q("INSERT INTO workers(id,user_id,worker_type,approval_status,availability_status) VALUES(1,1,'TECHNICIAN','APPROVED','AVAILABLE');")
    objects={}
    def proof(i,revision):
        t=tasks[i]; pid=i*10+revision
        q(f"INSERT INTO service_task_proofs(id,task_id,assignment_id,technician_worker_id,revision_number,work_summary,evidence_sha256,submitted_by_user_id,submitted_at,request_id,request_fingerprint) VALUES({pid},{t},{i},1,{revision},'Synthetic inspection',UNHEX(REPEAT('aa',32)),1,UTC_TIMESTAMP(6),'proof-{pid}',UNHEX(REPEAT('bb',32)));")
        for n,category in enumerate(('BEFORE','AFTER'),1):
            if i==3 and n==2: continue
            key=f'service-{pid}-{n}'; payload=key.encode(); objects[key]=payload
            q(f"INSERT INTO service_task_photos(proof_id,photo_number,evidence_category,storage_key,content_sha256,file_size_bytes,content_type,stored_at,verified_at) VALUES({pid},{n},'{category}','{key}',UNHEX('{hashlib.sha256(payload).hexdigest()}'),{len(payload)},'image/png',UTC_TIMESTAMP(6),UTC_TIMESTAMP(6));")
        return pid
    for i,t in tasks.items():
        q(f"INSERT INTO task_assignments(id,task_id,worker_id,assignment_method,status,assigned_at,ended_at) VALUES({i},{t},1,'VENDOR_TECHNICIAN_ASSIGNMENT','COMPLETED',UTC_TIMESTAMP(6),UTC_TIMESTAMP(6));")
        pid=proof(i,1)
        q(f"INSERT INTO task_evidence_snapshot_service_proofs(snapshot_id,task_id,proof_id) VALUES({i},{t},{pid});")
        c=factory()
        try:
            with c.cursor() as cur:
                cur.execute('SELECT * FROM service_task_proofs WHERE id=%s',(pid,)); p=cur.fetchone()
                cur.execute('SELECT * FROM service_task_photos WHERE proof_id=%s ORDER BY photo_number',(pid,)); photos=list(cur.fetchall())
        finally:c.close()
        cid=int(q(f'SELECT contract_snapshot_id FROM tasks WHERE id={t}'))
        d=fingerprint({'version':'getman-evidence-v1','task':t,'snapshot':i,'contract':cid,'items':[{'proof':p,'photos':photos}]}).hex()
        q(f"UPDATE task_evidence_snapshots SET evidence_sha256=UNHEX('{d}') WHERE id={i};")
    proof(4,2)
    objects.pop('service-51-1')
    def storage(p):
        data=objects.get(p['storage_key']); return data is not None and len(data)==p['file_size_bytes'] and hashlib.sha256(data).digest()==p['content_sha256']
    def approve(i): return finalize(factory,1,'synthetic-session',tasks[i],i,f'admin-{i}',adapter(storage,lambda f,m:i!=2,lambda *a:False))
    results=[]
    def record(name):
        results.append(name+'\tPASS'); (run/'writer_results.tsv').write_text('\n'.join(results)+'\n'); print('PASS:',name,flush=True)
    def check(i,done):
        t=tasks[i]
        assert q(f'SELECT status FROM tasks WHERE id={t}')==('COMPLETED' if done else 'AWAITING_FINAL_APPROVAL')
        assert q(f'SELECT COUNT(*) FROM vendor_payables WHERE task_id={t}')==str(int(done))
        assert q(f'SELECT COUNT(*) FROM device_task_slots WHERE reserved_task_id={t}')==str(int(not done))
        assert q(f"SELECT COUNT(*) FROM task_approvals WHERE task_id={t} AND approval_stage='ADMIN'")==str(int(done))
        assert q('SELECT availability_status FROM workers WHERE id=1')=='AVAILABLE'
    # Reconciliation candidate: authenticate again, lock parent, verify exact committed identity.
    reconciliation = 'from final_approval import digest, require, Rejected\n\ndef reconcile(factory, actor, session, task, snapshot, request):\n    conn=factory()\n    try:\n        conn.begin()\n        with conn.cursor() as c:\n            def one(sql,args):\n                c.execute(sql,args); return c.fetchone()\n            u=one(\'SELECT status FROM users WHERE id=%s FOR UPDATE\',(actor,))\n            require(u and u[\'status\']==\'ACTIVE\',\'actor\')\n            r=one(\'SELECT authorization_revision FROM auth_user_revisions WHERE user_id=%s FOR UPDATE\',(actor,))\n            s=one(\'SELECT authorization_revision FROM auth_sessions WHERE session_id=%s AND user_id=%s AND revoked_at IS NULL AND issued_at<=UTC_TIMESTAMP(6) AND expires_at>UTC_TIMESTAMP(6) FOR UPDATE\',(session,actor))\n            require(r and s and r==s,\'session\')\n            require(one("SELECT ur.role_id FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=%s AND BINARY r.code=\'ADMIN\' FOR UPDATE",(actor,)), \'role\')\n            t=one(\'SELECT id,status,contract_snapshot_id,vendor_id FROM tasks WHERE id=%s FOR UPDATE\',(task,))\n            require(t,\'task\')\n            a=one(\'SELECT id,task_id,snapshot_id,vendor_id,approval_stage,decision,request_fingerprint FROM task_approvals WHERE actor_user_id=%s AND request_id=%s FOR UPDATE\',(actor,request))\n            if a is None: return None  # Not observed; never permission to retry an uncertain commit.\n            require(a[\'task_id\']==task and a[\'snapshot_id\']==snapshot and a[\'vendor_id\']==t[\'vendor_id\'] and a[\'approval_stage\']==\'ADMIN\' and a[\'decision\']==\'APPROVED\' and a[\'request_fingerprint\']==digest([\'final-approval-v1\',actor,task,snapshot,request]),\'request mismatch\')\n            p=one(\'SELECT id FROM vendor_payables WHERE task_id=%s AND final_approval_id=%s AND snapshot_id=%s AND contract_snapshot_id=%s AND vendor_id=%s FOR UPDATE\',(task,a[\'id\'],snapshot,t[\'contract_snapshot_id\'],t[\'vendor_id\']))\n            require(p and t[\'status\']==\'COMPLETED\',\'inconsistent committed outcome\')\n            return a[\'id\'],p[\'id\']\n    finally:\n        try: conn.rollback()\n        finally: conn.close()\n'
    (run/'reconciliation.py').write_text(reconciliation)
    from reconciliation import reconcile
    def lookup(i,request=None,snapshot=None):
        return reconcile(factory,1,'synthetic-session',tasks[i],snapshot or i,request or f'admin-{i}')
    result=approve(1);check(1,True)
    assert lookup(1)==result and lookup(1)==result
    check(1,True);record('committed request replay without writes')
    try: lookup(1,snapshot=2)
    except Rejected: pass
    else: raise RuntimeError('changed request accepted')
    record('changed fingerprint rejected')
    assert lookup(6) is None;check(6,False);record('absent outcome remains unresolved')
    from final_approval import CommitUnknown
    class LostAck:
        def __init__(self,c): self.c=c
        def __getattr__(self,n): return getattr(self.c,n)
        def commit(self):
            self.c.commit();raise OSError('synthetic lost acknowledgement')
    try: finalize(lambda:LostAck(factory()),1,'synthetic-session',tasks[7],7,'admin-7',adapter(storage,lambda *a:True,lambda *a:False))
    except CommitUnknown: pass
    else: raise RuntimeError('unknown commit not surfaced')
    assert lookup(7) is not None;check(7,True);record('lost commit acknowledgement reconciled')
    q("UPDATE auth_sessions SET revoked_at=UTC_TIMESTAMP(6) WHERE session_id='synthetic-session'")
    try: lookup(1)
    except Rejected: pass
    else: raise RuntimeError('revoked session accepted')
    record('revoked session replay rejected')
    q("UPDATE auth_sessions SET revoked_at=NULL WHERE session_id='synthetic-session'")
    # Cooperative correction protocol demonstration, not enforcement on existing writers.
    locked=threading.Event();release=threading.Event();entered=threading.Event()
    def correction():
        c=factory()
        try:
            c.begin()
            with c.cursor() as cur:
                cur.execute('SELECT status FROM tasks WHERE id=%s FOR UPDATE',(tasks[8],));assert cur.fetchone()['status']=='AWAITING_FINAL_APPROVAL'
                locked.set();assert release.wait(5)
                cur.execute('INSERT INTO task_evidence_snapshots(task_id,revision_number,evidence_sha256,created_by_user_id,created_at) VALUES(%s,2,%s,1,UTC_TIMESTAMP(6))',(tasks[8],bytes(32)))
            c.commit()
        finally:c.close()
    def competing():
        entered.set()
        try:approve(8)
        except Rejected as exc: assert 'stale evidence' in str(exc);return
        raise RuntimeError('stale approval accepted')
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(correction)
        try:
            assert locked.wait(5);b=pool.submit(competing);assert entered.wait(5)
        finally:release.set()
        a.result(timeout=15);b.result(timeout=15)
    check(8,False);record('cooperative correction invalidates old snapshot')
    print('Approval reconciliation: 6/6 PASS; cooperative lock protocol only')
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
(cd "$RUN"; sha256sum runtime_identity.tsv runtime.log installed_triggers.txt writer_results.tsv contract_writer_retry_v2.py final_approval.py evidence.py reconciliation.py > J2AL_SHA256SUMS; sha256sum -c J2AL_SHA256SUMS)
echo "Trigger installation and rollback: PASS; approval reconciliation tests: 6/6 PASS"
echo "Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE"
echo "Evidence: $RUN"
