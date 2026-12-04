import os
import json
import stat
from pathlib import Path

root=Path(__file__).resolve().parents[1]

snapshot=root/"config/runtime.private.json"

fd=os.open(
    snapshot,
    os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
)

with os.fdopen(fd,"r") as f:

    info=os.fstat(f.fileno())

    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError("Invalid startup configuration")

    if info.st_uid!=os.getuid():
        raise RuntimeError("Invalid configuration owner")

    if stat.S_IMODE(info.st_mode)!=0o600:
        raise RuntimeError("Invalid configuration permissions")

    config=json.load(f)

cwd=Path(config["cwd"])

if cwd!=Path.home()/"getman":
    raise RuntimeError("Invalid application directory")

argv=config["argv"]
environment=config["environment"]

if "backend.main:app" not in argv:
    raise RuntimeError("Invalid application entry point")

if "8100" not in argv:
    raise RuntimeError("Invalid API port")

if "127.0.0.1" not in argv:
    raise RuntimeError("Invalid API bind address")

python=cwd/"venv/bin/python"

if not python.is_file():
    raise RuntimeError("Application interpreter missing")

environment["PYTHONUNBUFFERED"]="1"
environment["PYTHONDONTWRITEBYTECODE"]="1"

os.chdir(cwd)

os.execve(
    str(python),
    [str(python),*argv[1:]],
    environment
)
