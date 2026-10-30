#!/usr/bin/env bash
# Smoke test before generating the dataset: preflight (ping provider) -> one single session, no memory.
# Writes only to a temp dir, never data/dev.
# Usage: bash scripts/run_pilot.sh [SESSION_ID]   (default S001)
set -euo pipefail

cd "$(dirname "$0")/.."
SESSION="${1:-S001}"
OUT="$(mktemp -d)/${SESSION}.json"
BIN=".venv/bin"

echo "== 1/2 preflight --ping"
"$BIN/sim-preflight" --ping

echo "== 2/2 sample session ${SESSION} (không memory)"
"$BIN/sim-sample" --session "$SESSION" > "$OUT"
echo "Pilot xong: $OUT"
