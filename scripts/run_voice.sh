#!/usr/bin/env bash
# Start the voice call stack with the models chosen by setup_voice.sh: VieNeu-TTS server → gateway → UI.
# Usage: bash scripts/run_voice.sh [--no-ui] [--no-tts] [--port 8000]
# Logs: logs/voice/{tts,gateway,ui}.log. Ctrl-C stops all three. Postgres + Qdrant must be up (docker compose up -d --wait).
set -euo pipefail

cd "$(dirname "$0")/.."
export PYTHONUTF8=1  # Windows: Vietnamese output in pipes and log files

WITH_UI=1
WITH_TTS=1
API_PORT=8000
while [ $# -gt 0 ]; do
  case "$1" in
    --no-ui) WITH_UI=0; shift ;;
    --no-tts) WITH_TTS=0; shift ;;
    --port) API_PORT="$2"; shift 2 ;;
    -h|--help) sed -n '2,4p' "$0"; exit 0 ;;
    *) echo "Tham số không hợp lệ: $1" >&2; exit 2 ;;
  esac
done

[ -f .env.voice ] || { echo "Chưa có .env.voice: chạy bash scripts/setup_voice.sh trước" >&2; exit 1; }
set -a
# shellcheck disable=SC1091
. ./.env.voice
set +a
[ "${VOICE_TTS:-vieneu}" = none ] && WITH_TTS=0
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=.venv/Scripts/python.exe; fi

mkdir -p logs/voice
PIDS=""
cleanup() {
  for pid in $PIDS; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

wait_http() {  # url, seconds, name, pid
  for _ in $(seq 1 "$2"); do
    curl -s -m 1 "$1" >/dev/null 2>&1 && return 0
    kill -0 "$4" 2>/dev/null || { echo "$3 dừng khi khởi động, xem logs/voice/" >&2; return 1; }
    sleep 1
  done
  echo "$3 chưa sẵn sàng sau $2 s, xem logs/voice/" >&2
  return 1
}

if [ "$WITH_TTS" = 1 ]; then
  tts_port="${VOICE_TTS_URL##*:}"
  echo "== TTS VieNeu ($VOICE_TTS_VOICE, ${VIENEU_BACKEND:-onnx} $VIENEU_PRECISION) :$tts_port"
  # VieNeu venv python: .venv/Scripts on Windows (Git Bash), .venv/bin on macOS/Linux.
  (cd "$VOICE_TTS_DIR" && tts_py=.venv/bin/python && { [ -x "$tts_py" ] || tts_py=.venv/Scripts/python.exe; } &&
    PORT="$tts_port" HOST=127.0.0.1 VIENEU_BACKEND="${VIENEU_BACKEND:-onnx}" VIENEU_PRECISION="$VIENEU_PRECISION" \
    exec "$tts_py" -m apps.openai_speech) >logs/voice/tts.log 2>&1 &
  last=$!; PIDS="$PIDS $last"
  wait_http "$VOICE_TTS_URL/health" 300 "TTS" "$last"
else
  export VOICE_TTS_URL=http://127.0.0.1:9  # nothing listens: the call goes on in text (tts_error)
  echo "== TTS tắt: agent trả lời bằng chữ"
fi

if [ "${ASR_BACKEND:-}" = whisper_cpp ]; then
  ASR_CPP_URL="${ASR_CPP_URL:-http://127.0.0.1:8012}"; export ASR_CPP_URL
  [ -f "${ASR_CPP_MODEL:-}" ] || { echo "ASR_CPP_MODEL không trỏ tới file ggml (.env.voice)" >&2; exit 1; }
  command -v whisper-server >/dev/null || { echo "Thiếu whisper-server (macOS: brew install whisper-cpp)" >&2; exit 1; }
  echo "== ASR whisper.cpp :${ASR_CPP_URL##*:}"
  whisper-server -m "$ASR_CPP_MODEL" -l "${ASR_LANGUAGE:-vi}" -bs 1 -bo 1 -sns \
    --host 127.0.0.1 --port "${ASR_CPP_URL##*:}" >logs/voice/asr.log 2>&1 &
  last=$!; PIDS="$PIDS $last"
  wait_http "$ASR_CPP_URL/" 120 "ASR whisper.cpp" "$last"
fi

echo "== Gateway :$API_PORT (ASR $ASR_BACKEND, $ASR_DEVICE)"
# PYTHONPATH=. so a git worktree runs its own code, not the editable install of another checkout.
API_PORT="$API_PORT" PYTHONPATH=. "$PY" -c "from gateway.api import main; main()" >logs/voice/gateway.log 2>&1 &
last=$!; PIDS="$PIDS $last"
wait_http "http://127.0.0.1:$API_PORT/health" 300 "Gateway" "$last"
echo "== Nạp model ASR (lần đầu có thể mất khoảng một phút)"
curl -s -X POST "http://127.0.0.1:$API_PORT/voice/warmup" >/dev/null
asr_ok=0
for _ in $(seq 1 300); do
  curl -s "http://127.0.0.1:$API_PORT/voice/health" | grep -q '"loaded":true' && { asr_ok=1; break; }
  # a finished warmup that failed reports its error code: no point waiting on
  state="$(curl -s -X POST "http://127.0.0.1:$API_PORT/voice/warmup")"
  case "$state" in *'"loading":false'*'"loaded":false'*) break ;; esac
  sleep 1
done
[ "$asr_ok" = 1 ] || echo "CẢNH BÁO: model ASR chưa nạp được (${state:-không có phản hồi}). Gọi thoại sẽ không nghe được: xem logs/voice/gateway.log, chạy lại bash scripts/setup_voice.sh --yes" >&2

if [ "$WITH_UI" = 1 ]; then
  echo "== UI :3000"
  API_URL="http://127.0.0.1:$API_PORT" pnpm --dir ui dev >logs/voice/ui.log 2>&1 &
  last=$!; PIDS="$PIDS $last"
  wait_http "http://localhost:3000/call" 180 "UI" "$last"
  echo
  echo "Sẵn sàng: http://localhost:3000/call  (dùng localhost, đeo tai nghe). Ctrl-C để tắt."
else
  echo
  echo "Sẵn sàng: gateway http://127.0.0.1:$API_PORT (GET /voice/health). Ctrl-C để tắt."
fi
wait
