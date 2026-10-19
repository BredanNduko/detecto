#!/usr/bin/env bash
# Start the Detecto backend and frontend together for a local demo.
#
#   bash run_dev.sh
#
# Requires the one-time setup described in README.md (venv + pip install + npm install).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

if [ ! -d "$BACKEND/.venv" ]; then
  echo "ERROR: backend/.venv not found. See README section 7." >&2
  exit 1
fi
if [ ! -d "$FRONTEND/node_modules" ]; then
  echo "ERROR: frontend/node_modules not found. Run 'cd frontend && npm install'." >&2
  exit 1
fi
if [ ! -f "$BACKEND/.env" ]; then
  echo "Copying .env.example to .env (edit RESET_TOKEN before real use)"
  cp "$BACKEND/.env.example" "$BACKEND/.env"
fi

cleanup() {
  echo
  echo "Stopping servers…"
  kill "${BACKEND_PID:-}" "${FRONTEND_PID:-}" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting backend on http://127.0.0.1:8000 …"
( cd "$BACKEND" && ./.venv/bin/uvicorn app.main:app --reload ) &
BACKEND_PID=$!

sleep 6
echo "Starting frontend on http://localhost:5173 …"
( cd "$FRONTEND" && npm run dev ) &
FRONTEND_PID=$!

echo
echo "Open http://localhost:5173  (Ctrl+C to stop both)"
wait
