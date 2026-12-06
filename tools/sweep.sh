#!/bin/sh
cd "$(dirname "$0")/.."
for cfg in "$@"; do
  echo "== $cfg"
  PYTHONIOENCODING=utf-8 TAG=sweep BPM_PARAMS="$cfg" python tools/evaluate.py ${N_VAR:-60} ${N_CONST:-30} ${SEED:-0} 2>&1 | grep -v -i "mpg123\|note:"
done
