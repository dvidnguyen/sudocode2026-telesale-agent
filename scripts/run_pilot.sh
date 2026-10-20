#!/usr/bin/env bash
# Pilot trước khi sinh đủ 120 session: preflight (ping provider) -> 1 session đơn -> 1 journey có memory.
# Dùng: bash scripts/run_pilot.sh [JOURNEY_ID] [SESSION_ID]   (mặc định J001 S001)
set -euo pipefail

cd "$(dirname "$0")/.."
JOURNEY="${1:-J001}"
SESSION="${2:-S001}"
RUN_ID="pilot-${JOURNEY}-$(date +%Y%m%d-%H%M%S)"
BIN=".venv/bin"

echo "== 1/3 preflight --ping"
"$BIN/sim-preflight" --ping

echo "== 2/3 sample session ${SESSION} (không memory) -> outputs/pilot/${SESSION}.json"
mkdir -p outputs/pilot
"$BIN/sim-sample" --session "$SESSION" > "outputs/pilot/${SESSION}.json"
echo "saved outputs/pilot/${SESSION}.json"

echo "== 3/3 batch journey ${JOURNEY} -> outputs/runs/${RUN_ID}"
"$BIN/sim-batch" --journeys "$JOURNEY" --run-id "$RUN_ID"

if [ -s "outputs/runs/${RUN_ID}/errors.jsonl" ]; then
  echo "Có lỗi, xem outputs/runs/${RUN_ID}/errors.jsonl"
  exit 1
fi
echo "Pilot xong: outputs/runs/${RUN_ID}/transcripts.jsonl"
