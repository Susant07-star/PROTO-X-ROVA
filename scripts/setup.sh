#!/usr/bin/env bash
# One-click setup script for PROTO-X-ROVA v2 on Linux / macOS / Raspberry Pi.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo ""
echo "============================================="
echo "  PROTO-X-ROVA v2 — Turnkey Setup"
echo "============================================="
echo ""

# 1. Check Python 3.11+
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 not found. Install Python 3.11+ first."
  exit 1
fi
PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || {
  echo "[ERROR] Python $PY_VER found, but Python 3.11+ is required."
  exit 1
}
echo "[OK] Python $PY_VER detected"

# 2. Check Node.js
if command -v node >/dev/null 2>&1; then
  echo "[OK] Node.js $(node -v) detected"
else
  echo "[WARN] Node.js not found. Install Node.js 20 LTS to build the React frontend."
fi

# 3. Create .venv and install Python dependencies
if [ ! -f ".venv/bin/python" ]; then
  echo "Creating virtual environment in .venv..."
  python3 -m venv .venv
else
  echo "[OK] Existing .venv found"
fi

echo "Installing Python dependencies (software/requirements.txt)..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r software/requirements.txt
echo "[OK] Python dependencies installed"

# 4. Build React frontend if present
if [ -f "software/frontend/package.json" ]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "[ERROR] npm is required to build software/frontend/."
    exit 1
  fi
  echo "Installing & building React + TypeScript frontend..."
  (cd software/frontend && npm install && npm run build)
  echo "[OK] React frontend built into software/frontend/dist/"
else
  echo "[INFO] software/frontend/package.json not present yet — skipping frontend build."
fi

# 5. Create .env from .env.example if missing
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "[CREATED] .env copied from .env.example — remember to add your GEMINI_API_KEY!"
else
  echo "[OK] Existing .env preserved"
fi

echo ""
echo "Setup complete! Next steps:"
echo "  1. Edit .env and set GEMINI_API_KEY"
echo "  2. Run ./scripts/start.sh        (HTTP)"
echo "  3. Run ./scripts/start.sh --https (Local HTTPS for phone mic/camera)"
