#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$HOME/getman"
cd "$ROOT"

if [[ "$(pwd -P)" != "$ROOT" ]]; then
    echo "ERROR: Unexpected project directory"
    exit 1
fi

echo "=== GETMAN V1 INSTALLATION ==="

python3 -m venv venv

./venv/bin/python -m pip install --upgrade pip
./venv/bin/python -m pip install -r requirements.txt

echo
echo "Installation completed."
echo "No MySQL database was created or modified."
echo
echo "Start development server:"
echo "cd ~/getman"
echo "./venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8100"
