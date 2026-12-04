#!/usr/bin/env bash
set -Eeuo pipefail

cd "$HOME/getman"

exec ./venv/bin/uvicorn backend.main:app     --host 127.0.0.1     --port 8100
