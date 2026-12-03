#!/usr/bin/env bash
# One-command browser test: fresh database, demo seed, server serving the built screens, then e2e/run.mjs.
#   PG_ADMIN_URL=postgresql://tt@127.0.0.1:55432/postgres apps/web/e2e/run.sh [screenshot-dir]
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
server="$here/../server"
admin="${PG_ADMIN_URL:-postgresql://tt@127.0.0.1:55432/postgres}"
db_url="${admin%/*}/tt_e2e"
shots="${1:-$here/e2e/screenshots}"
port="${E2E_PORT:-8765}"
work="$(mktemp -d)"

psql "$admin" -qc "DROP DATABASE IF EXISTS tt_e2e" -qc "CREATE DATABASE tt_e2e"
export TT_DATABASE_URL="${db_url/postgresql:/postgresql+psycopg:}"
(cd "$server" && uv run alembic upgrade head >/dev/null && uv run python -m tt_server.demo --out "$work/demo.json" >/dev/null)
(cd "$here" && npm run build >/dev/null)
# The night rule is off so the drone steps run at any hour (the readiness check shows it as a failure).
export TT_NIGHT_RULE=false TT_DATA_DIR="$work/var"
(cd "$server" && TT_WEB_DIST="$here/dist" uv run uvicorn tt_server.api.app:app --port "$port" --timeout-graceful-shutdown 3 >"$work/server.log" 2>&1) &
pid=$!
trap 'kill $pid 2>/dev/null || true; pkill -f "uvicorn tt_server.api.app:app --port $port" || true' EXIT
for _ in $(seq 1 60); do curl -sf "http://127.0.0.1:$port/health" >/dev/null && break; sleep 0.5; done
node "$here/e2e/run.mjs" "$work/demo.json" "http://127.0.0.1:$port" "$shots" || { tail -40 "$work/server.log"; exit 1; }
