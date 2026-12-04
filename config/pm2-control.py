import os
import sys
import json
import stat
import subprocess
from pathlib import Path

home=Path.home()/".pm2-getman"

def require(condition,message):
    if not condition:
        raise RuntimeError(message)

require(os.getuid()!=0,"Root execution prohibited")

require(
    os.environ.get("PM2_HOME")==str(home),
    "Incorrect PM2_HOME"
)

require(
    not home.is_symlink(),
    "Invalid PM2 directory"
)

info=home.stat()

require(info.st_uid==os.getuid(),"Invalid owner")

require(
    stat.S_IMODE(info.st_mode)==0o700,
    "Invalid directory permissions"
)

def validate_daemon():
    pidfile=home/"pm2.pid"

    require(
        pidfile.is_file() and not pidfile.is_symlink(),
        "Missing daemon identity"
    )

    pid=int(pidfile.read_text())
    proc=Path("/proc")/str(pid)

    require(
        proc.stat().st_uid==os.getuid(),
        "Invalid daemon owner"
    )

    require(
        os.fsencode(str(home)) in
        (proc/"cmdline").read_bytes(),
        "Incorrect PM2 daemon"
    )

    return pid

def pm2(*args):
    subprocess.run(
        ["/usr/bin/pm2",*args],
        check=True
    )

def validate_dump():
    dump=home/"dump.pm2"

    require(
        dump.is_file() and not dump.is_symlink(),
        "Invalid PM2 dump"
    )

    require(
        dump.stat().st_uid==os.getuid(),
        "Invalid dump owner"
    )

    require(
        stat.S_IMODE(dump.stat().st_mode)==0o600,
        "Invalid dump permissions"
    )

    rows=json.loads(dump.read_text())

    require(len(rows)==1,"Unexpected saved apps")

    r=rows[0]

    require(r["name"]=="getman-api","Invalid app")

    require(
        r["args"]==[
            str(Path.home()/"getman/config/start-getman.py")
        ],
        "Invalid launcher"
    )

action=sys.argv[1]

if action=="check":
    validate_dump()
    validate_daemon()
    print("PASS: Dedicated lifecycle identity")

elif action=="start":
    validate_dump()

    require(
        not any(
            os.path.lexists(home/name)
            for name in ("pm2.pid","rpc.sock","pub.sock")
        ),
        "Existing daemon or stale runtime files"
    )

    pm2("resurrect")
    validate_daemon()

elif action=="stop":
    validate_daemon()

    rows=json.loads(
        subprocess.check_output(
            ["/usr/bin/pm2","jlist"]
        )
    )

    require(
        all(r["name"]=="getman-api" for r in rows),
        "Unexpected running applications"
    )

    pm2("kill")

else:
    raise RuntimeError("Unsupported operation")
