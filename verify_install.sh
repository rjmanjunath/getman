#!/usr/bin/env bash
set -Eeuo pipefail

cd "$HOME/getman"

echo "=== GETMAN V1 VERIFICATION ==="

./venv/bin/python --version

./venv/bin/python - <<'CHECK'
import fastapi
import sqlalchemy
import pymysql
import uvicorn

from backend.main import app

print("FastAPI:", fastapi.__version__)
print("SQLAlchemy:", sqlalchemy.__version__)
print("PyMySQL:", pymysql.__version__)
print("Uvicorn:", uvicorn.__version__)
print("Application:", app.title)
print("Installation verification successful.")
CHECK

echo "No database connection or SQL execution performed."
