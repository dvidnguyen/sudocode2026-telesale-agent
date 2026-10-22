#!/usr/bin/env bash
# Smoke test trước khi sinh dataset: preflight (ping provider) -> 1 session đơn, không có memory.
# Output chỉ ghi ra thư mục tạm, không đụng tới data/dev.
# Dùng: bash scripts/run_pilot.sh [SESSION_ID]   (mặc định S001)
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
