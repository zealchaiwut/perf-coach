#!/usr/bin/env bash
# One command: start the webapp and the compute worker (scheduled syncs) together.
# Usage: scripts/start_all.sh [uat|prd]   (default: ENVIRONMENT from .env, else uat)
set -euo pipefail
cd "$(dirname "$0")/.."
[ $# -ge 1 ] && export ENVIRONMENT="$1"

./start_worker.sh &
WORKER_PID=$!
trap 'kill "$WORKER_PID" 2>/dev/null || true' EXIT INT TERM

if [ "$(printf '%s' "${ENVIRONMENT:-uat}" | tr '[:upper:]' '[:lower:]')" = "prd" ]; then
  ./start_prd.sh
else
  ./start_uat.sh
fi
