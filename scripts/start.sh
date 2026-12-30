#!/usr/bin/env bash
# One-click launcher for PROTO-X-ROVA v2 on Linux / macOS / Raspberry Pi.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

HTTPS=0
DEV=0
PORT="${WEB_PORT:-8080}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --https) HTTPS=1; shift ;;
    --dev) DEV=1; shift ;;
    --port) PORT="$2"; shift 2 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

if [ ! -f ".venv/bin/python" ]; then
  echo "[ERROR] .venv not found. Run ./scripts/setup.sh first."
  exit 1
fi

if [ ! -f "software/backend/app/api/main.py" ]; then
  echo "[ERROR] Backend app (software/backend/app/api/main.py) has not been implemented yet. See docs/roadmap.md."
  exit 1
fi

ARGS=(-m uvicorn app.api.main:app --app-dir software/backend --host 0.0.0.0 --port "$PORT")
[ "$DEV" -eq 1 ] && ARGS+=(--reload)

SCHEME="http"
if [ "$HTTPS" -eq 1 ]; then
  if [ ! -f "certs/cert.pem" ] || [ ! -f "certs/key.pem" ]; then
    echo "Generating self-signed TLS certificate in certs/..."
    .venv/bin/python software/tools/generate_cert.py
  fi
  ARGS+=(--ssl-certfile certs/cert.pem --ssl-keyfile certs/key.pem)
  SCHEME="https"
fi

echo "Starting PROTO-X-ROVA v2 at ${SCHEME}://localhost:${PORT} (TCP :4000 chassis, :4001 arms)"
exec .venv/bin/python "${ARGS[@]}"
