#!/usr/bin/env bash
# One command for BTC grading: install, start Postgres + Qdrant, index the policy documents, run the scenarios with
# and without memory, score them with BTC's script. Run from anywhere; paths are relative to the repo root.
# Usage: bash scripts/run_btc.sh [--scenarios DIR] [--out DIR] [--skip-install] [--dry-run]
#   --scenarios DIR   scenario .json files (default: BTC-Data-Vong1-TEAMS/test_set/public_sample)
#   --out DIR         results folder (default: runs/btc-<timestamp>)
#   --skip-install    the environment and the index already exist
#   --dry-run         print the commands, run nothing
set -euo pipefail

cd "$(dirname "$0")/.."
export PYTHONUTF8=1
export PYTHONPATH="."

SCENARIOS="BTC-Data-Vong1-TEAMS/test_set/public_sample"
OUT=""
INSTALL=1
DRY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --scenarios) SCENARIOS="${2:?--scenarios cần một thư mục}"; shift 2 ;;
    --out) OUT="${2:?--out cần một thư mục}"; shift 2 ;;
    --skip-install) INSTALL=0; shift ;;
    --dry-run) DRY=1; shift ;;
    *) echo "Tham số không hợp lệ: $1" >&2; exit 2 ;;
  esac
done
[ -d "$SCENARIOS" ] || { echo "Không thấy thư mục kịch bản: $SCENARIOS" >&2; exit 2; }
OUT="${OUT:-runs/btc-$(date +%Y%m%d-%H%M%S)}"
# The measured system (models of every role, Jev modes, RAG, filler). A value already in the shell wins.
export HARNESS_RUNTIME="${HARNESS_RUNTIME:-config/runtime.json}"

# Python path: .venv/Scripts on Windows (Git Bash), .venv/bin on macOS/Linux.
venv_python() {
  if [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; else echo .venv/bin/python; fi
}
run() {
  echo "+ $*"
  [ "$DRY" = 1 ] || "$@"
}

# Fails on a missing key before anything large is downloaded. Prints variable names only.
check_keys() {
  echo "== Kiểm tra key (chỉ tên biến, không in giá trị). Cấu hình: $HARNESS_RUNTIME"
  [ "$DRY" = 1 ] && return 0
  "$(venv_python)" - <<'EOF'
import json, os, sys
from config.env import load_env_file
from core.llm.providers import PROVIDERS, has_key

load_env_file()
source = os.environ["HARNESS_RUNTIME"]
if source.endswith(".json"):
    with open(source, encoding="utf-8") as f:
        roles = json.load(f)["roles"]
    needed = {r["provider"] for name, r in roles.items() if name != "judge"}
    missing = sorted(PROVIDERS[p].key_env for p in needed if not has_key(p))
    if missing:
        sys.exit(f"Thiếu trong .env: {', '.join(missing)}. Điền rồi chạy lại.")
    if "judge" in roles and not has_key("typesafe"):
        print("Cảnh báo: chưa có TYPESAFE_API_KEY, guard lớp 2 (Jev) sẽ không chặn được gì (README mục 4.1).")
EOF
}

if [ "$INSTALL" = 1 ]; then
  echo "== 1/4 Cài đặt: .venv, .env, Docker (Postgres + Qdrant), bảng bộ nhớ"
  run bash scripts/install.sh
  check_keys
  echo "== 2/4 Thư viện RAG và index tài liệu chính sách (lần đầu tải model BAAI/bge-m3)"
  PY="$(venv_python)"
  if command -v uv >/dev/null 2>&1; then
    run uv pip install --python "$PY" "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi
  else
    run "$PY" -m pip install "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi
  fi
  run "$PY" -m core.knowledge.sparse_colbert.impl.indexer
else
  echo "== 1-2/4 Bỏ qua cài đặt (--skip-install)"
  check_keys
  run docker compose up -d --wait
fi
PY="$(venv_python)"

echo "== 3/4 Chạy kịch bản (lần lượt từng kịch bản để độ trễ đo đúng)"
run mkdir -p "$OUT"
run "$PY" run_eval.py --scenarios "$SCENARIOS" --config full --parallel 1 --out "$OUT/trace.jsonl"
run "$PY" run_eval.py --scenarios "$SCENARIOS" --config baseline_no_memory --parallel 1 --out "$OUT/trace_baseline.jsonl"

echo "== 4/4 Chấm"
run "$PY" BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios "$SCENARIOS" \
  --trace "$OUT/trace.jsonl" --baseline "$OUT/trace_baseline.jsonl" --out "$OUT/report_btc.json"
run "$PY" -m eval.runners.score --scenarios "$SCENARIOS" \
  --full "$OUT/trace.jsonl" --baseline "$OUT/trace_baseline.jsonl" --out "$OUT/report.json" --md "$OUT/report.md"
run "$PY" -m eval.runners.cost "$OUT/trace.jsonl" --price-in 0.40 --price-out 1.60 --price-cached 0.10 --md "$OUT/cost.md"

echo
echo "Xong. Trace nộp chấm: $OUT/trace.jsonl · baseline: $OUT/trace_baseline.jsonl · bảng chỉ số: $OUT/report.md"
