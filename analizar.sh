#!/usr/bin/env bash
cd "$(dirname "${BASH_SOURCE[0]}")"
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY="${PYTHON:-python3}"; fi
"$PY" -m bpm_analyzer "$@"
