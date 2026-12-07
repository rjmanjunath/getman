#!/usr/bin/env bash
set -Eeuo pipefail

if [ "$WSL_DISTRO_NAME" != "GETMAN-Ubuntu" ]; then
    echo "STOP: Incorrect environment"
    exit 1
fi

cd "$HOME/getman"

export APP_ENV=development
export EXTERNAL_AUTH_ENABLED=false
export LOCAL_EXTERNAL_AUTH_ENABLED=true

exec "$HOME/.venvs/getman/bin/python" \
-m uvicorn backend.main:app \
--host 127.0.0.1 \
--port 8000
