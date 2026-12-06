#!/usr/bin/env bash
set -eu
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$SRC"
if [ -x "$SRC/.venv/bin/python" ]; then PY="$SRC/.venv/bin/python"; else PY="${PYTHON:-python3}"; fi
if [ "${1:-}" = "--cli" ]; then shift; exec "$PY" -m bpm_analyzer "$@"; fi
exec "$PY" app.py "$@"
