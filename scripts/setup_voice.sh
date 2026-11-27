#!/usr/bin/env bash
# Set up the voice call (docs/architecture/voice/voicestream/README.md): ASR libs + model, VieNeu-TTS server, UI deps.
# Everything is downloaded under models/voice/ (gitignored); the choice is written to .env.voice for run_voice.sh.
#
# Usage: bash scripts/setup_voice.sh                 interactive: scans the machine, lists options (+ Other)
#        bash scripts/setup_voice.sh [flags]         no questions (CI, scripts, re-runs)
#   --profile        auto (detect) · gpu (NVIDIA) · mac (Apple Silicon) · cpu (no GPU) · cpu-low (weak CPU)
#   --asr            whisper-turbo (openai/whisper-large-v3-turbo, the only ASR)
#   --asr-model      a local folder (or Hugging Face repo id) holding Whisper large-v3-turbo
#   --asr-backend    whisper_turbo (transformers) · whisper_cpp (whisper-server). First setup on a Mac that has
#                    whisper-server takes whisper_cpp, else whisper_turbo
#   --asr-cpp-model  a local ggml file of Whisper large-v3-turbo; without it the script downloads one (~1.6 GB)
#   --device         auto (CUDA, then Apple GPU, else CPU) · cpu · cuda
#   --tts            vieneu · none (agent answers in text only)
#   --tts-backend    onnx (CPU) · pytorch (NVIDIA GPU)
#   --tts-precision  fp32 · int8 (CPU only, ≈2× faster, needs VNNI: Intel ≥ Ice Lake / Alder Lake, AMD Zen 4)
#   --tts-voice      VieNeu preset (default "Xuân Vĩnh", the agent voice of the audio dataset)
#   --no-ui          skip `pnpm install` for ui/
#   --interactive    ask even when flags are given · --yes  never ask
# Idempotent: what is already there (model folder, VieNeu clone, venvs) is kept. Run scripts/install.sh first.
# A rewrite of .env.voice keeps its ASR backend, whisper.cpp settings and prompt switch (old file: .env.voice.bak).
set -euo pipefail

cd "$(dirname "$0")/.."
export PYTHONUTF8=1  # Windows: Vietnamese output in pipes and log files
ROOT="$(pwd -W 2>/dev/null || pwd)"  # Git Bash: C:/... form, readable by Windows Python

PROFILE=auto
ASR=""; ASR_MODEL=""; ASR_BACKEND_IN=""; CPP_MODEL=""; DEVICE=""; TTS=""; TTS_BACKEND=""; PRECISION=""
VOICE="Xuân Vĩnh"
WITH_UI=1
INTERACTIVE=0
if [ $# -eq 0 ] && [ -t 0 ]; then INTERACTIVE=1; fi
while [ $# -gt 0 ]; do
  case "$1" in
    --profile) PROFILE="$2"; shift 2 ;;
    --asr) ASR="$2"; shift 2 ;;
    --asr-model) ASR_MODEL="$2"; shift 2 ;;
    --asr-backend) ASR_BACKEND_IN="$2"; shift 2 ;;
    --asr-cpp-model) CPP_MODEL="$2"; shift 2 ;;
    --device) DEVICE="$2"; shift 2 ;;
    --tts) TTS="$2"; shift 2 ;;
    --tts-backend) TTS_BACKEND="$2"; shift 2 ;;
    --tts-precision) PRECISION="$2"; shift 2 ;;
    --tts-voice) VOICE="$2"; shift 2 ;;
    --no-ui) WITH_UI=0; shift ;;
    --interactive) INTERACTIVE=1; shift ;;
    --yes|-y) INTERACTIVE=0; shift ;;
    -h|--help) sed -n '2,25p' "$0"; exit 0 ;;
    *) echo "Tham số không hợp lệ: $1 (xem --help)" >&2; exit 2 ;;
  esac
done

# --- scan the machine -------------------------------------------------------------------------------------------
has_vnni() {  # int8 ONNX without VNNI "babbles" (VieNeu docs/streaming.md), so int8 only when detected
  if [ -r /proc/cpuinfo ]; then grep -qiE 'avx512_vnni|avx_vnni' /proc/cpuinfo
  else sysctl -n machdep.cpu.leaf7_features machdep.cpu.features 2>/dev/null | grep -qi 'VNNI'; fi
}
OS="$(uname -s) $(uname -m)"
if [ -r /proc/cpuinfo ]; then CPU="$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ *//')"
else CPU="$(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo '?')"; fi
if [ -r /proc/meminfo ]; then RAM_GB=$(( $(grep MemTotal /proc/meminfo | awk '{print $2}') / 1024 / 1024 ))
else RAM_GB=$(( $(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1024 / 1024 / 1024 )); fi
NVIDIA=""
if command -v nvidia-smi >/dev/null 2>&1; then NVIDIA="$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null | head -2 | tr '\n' ';')"; fi
APPLE=0; [ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] && APPLE=1
VNNI=0; has_vnni && VNNI=1
INT8=fp32; [ "$VNNI" = 1 ] && INT8=int8
if [ -n "$NVIDIA" ]; then DETECTED=gpu; elif [ "$APPLE" = 1 ]; then DETECTED=mac; else DETECTED=cpu; fi

echo "Máy này:"
echo "  hệ điều hành  $OS"
echo "  CPU           $CPU · VNNI: $([ "$VNNI" = 1 ] && echo có || echo không)"
echo "  RAM           ${RAM_GB} GB"
echo "  GPU NVIDIA    ${NVIDIA:-không có}"
echo "  Apple Silicon $([ "$APPLE" = 1 ] && echo có || echo không)"
echo "  → đề xuất --profile $DETECTED"
[ "$RAM_GB" -gt 0 ] && [ "$RAM_GB" -lt 8 ] && echo "  (RAM < 8 GB: nên chọn cpu-low hoặc tắt TTS)"
echo

# --- interactive menus --------------------------------------------------------------------------------------------
# choose [--no-other] "question" default_index option... → $PICK (first word of the option, or free text when the
# last item "Other" is picked; $PICK_OTHER=1 then)
choose() {
  local other=1
  if [ "$1" = --no-other ]; then other=0; shift; fi
  local q="$1" def="$2"; shift 2
  local n=$# i=1 ans
  echo "$q"
  for opt in "$@"; do
    if [ "$i" = "$def" ]; then echo "  $i) $opt  [mặc định]"; else echo "  $i) $opt"; fi
    i=$((i + 1))
  done
  [ "$other" = 1 ] && echo "  $((n + 1))) Other (tự nhập)"
  local max=$((n + other))
  while true; do
    printf "Chọn [%s]: " "$def"; read -r ans || ans=""
    ans="${ans:-$def}"
    if [ "$other" = 1 ] && [ "$ans" = "$((n + 1))" ]; then printf "Nhập giá trị: "; read -r PICK; [ -n "$PICK" ] && { PICK_OTHER=1; return; }; continue; fi
    case "$ans" in *[!0-9]*|"") echo "Nhập số từ 1 tới $max";; *)
      if [ "$ans" -ge 1 ] && [ "$ans" -le "$n" ]; then
        i=1; for opt in "$@"; do [ "$i" = "$ans" ] && { PICK="${opt%% *}"; PICK_OTHER=0; return; }; i=$((i + 1)); done
      fi
      echo "Nhập số từ 1 tới $max";;
    esac
  done
}

if [ "$INTERACTIVE" = 1 ]; then
  case "$DETECTED" in gpu) d=1 ;; mac) d=2 ;; *) d=3 ;; esac
  choose --no-other "1. Cấu hình máy:" "$d" \
    "gpu       — card NVIDIA: Whisper large-v3-turbo trên CUDA, VieNeu trên GPU" \
    "mac       — Apple Silicon: Whisper large-v3-turbo trên GPU Mac, VieNeu CPU" \
    "cpu       — không GPU: Whisper large-v3-turbo trên CPU (chậm hơn GPU), VieNeu CPU ($INT8)" \
    "cpu-low   — máy yếu: Whisper large-v3-turbo trên CPU (chậm, ~1,6 GB RAM), VieNeu CPU ($INT8)" \
    "custom    — tự chọn từng phần (ASR, thiết bị, TTS, giọng; mỗi phần có Other để tự nhập)"
  PROFILE="$PICK"
  if [ "$PROFILE" = custom ]; then
    PROFILE="$DETECTED"
    echo
    choose "2. Model ASR (chỉ có Whisper large-v3-turbo; Other = thư mục local chứa bản turbo):" 1 \
      "whisper-turbo      — Whisper large-v3-turbo (~1,6 GB)"
    if [ "$PICK_OTHER" = 1 ]; then ASR_MODEL="$PICK"; ASR_BACKEND_IN=whisper_turbo
    else ASR="$PICK"; fi
    echo
    case "$DETECTED" in gpu) d=3 ;; mac) d=1 ;; *) d=2 ;; esac
    choose --no-other "3. Thiết bị chạy ASR (core/asr chỉ nhận ba giá trị này):" "$d" "auto  — CUDA, rồi GPU Mac, rồi CPU" "cpu" "cuda  — card NVIDIA"
    DEVICE="$PICK"
    echo
    case "$DETECTED" in gpu) d=3 ;; *) [ "$VNNI" = 1 ] && d=2 || d=1 ;; esac
    choose "4. TTS:" "$d" \
      "onnx-fp32     — VieNeu trên CPU, máy nào cũng chạy" \
      "onnx-int8     — VieNeu CPU nhanh ~2×, CHỈ khi CPU có VNNI (máy này: $([ "$VNNI" = 1 ] && echo có || echo không))" \
      "pytorch-fp32  — VieNeu trên card NVIDIA" \
      "none          — không TTS, agent trả lời bằng chữ"
    [ "$PICK_OTHER" = 1 ] && { echo "TTS hiện chỉ có VieNeu; engine khác cần thêm client trong core/voice/tts.py" >&2; exit 2; }
    case "$PICK" in none) TTS=none ;; *) TTS=vieneu; TTS_BACKEND="${PICK%-*}"; PRECISION="${PICK#*-}" ;; esac
  fi
  if [ "${TTS:-vieneu}" = vieneu ]; then
    echo
    choose "5. Giọng agent (VieNeu):" 1 "Xuân Vĩnh   — nam, Bắc (giọng agent của dataset audio)" \
      "Ngọc Huyền  — nữ, Bắc" "Hải Đăng    — nam, Bắc" "Mai Anh     — nữ, Bắc" "Thục Đoan" "Quang Sơn   — nam, Trung"
    if [ "$PICK_OTHER" = 1 ]; then VOICE="$PICK"
    else case "$PICK" in Xuân) VOICE="Xuân Vĩnh" ;; Ngọc) VOICE="Ngọc Huyền" ;; Hải) VOICE="Hải Đăng" ;; Mai) VOICE="Mai Anh" ;;
      Thục) VOICE="Thục Đoan" ;; Quang) VOICE="Quang Sơn" ;; esac; fi
  fi
  echo
fi

[ "$PROFILE" = auto ] && PROFILE="$DETECTED"
case "$PROFILE" in
  gpu)     P_ASR=whisper-turbo;    P_DEVICE=cuda; P_TTS_BACKEND=pytorch; P_PRECISION=fp32 ;;
  mac)     P_ASR=whisper-turbo;    P_DEVICE=auto; P_TTS_BACKEND=onnx;    P_PRECISION=fp32 ;;
  cpu)     P_ASR=whisper-turbo;    P_DEVICE=cpu;  P_TTS_BACKEND=onnx;    P_PRECISION=$INT8 ;;
  cpu-low) P_ASR=whisper-turbo;    P_DEVICE=cpu;  P_TTS_BACKEND=onnx;    P_PRECISION=$INT8 ;;
  *) echo "--profile không hợp lệ: $PROFILE" >&2; exit 2 ;;
esac
[ -z "$ASR_MODEL" ] && ASR="${ASR:-$P_ASR}"

# Value of a variable in the .env.voice of an earlier run, without quotes ("" when absent).
old() { [ -f .env.voice ] && sed -n "s/^$1=//p" .env.voice | tail -1 | tr -d '\r' | sed 's/^"//; s/"$//'; return 0; }
case "$ASR_BACKEND_IN" in ""|whisper_turbo|whisper_cpp) ;; *) echo "--asr-backend không hợp lệ: $ASR_BACKEND_IN" >&2; exit 2 ;; esac
OLD_BACKEND="$(old ASR_BACKEND)"  # an old value no longer supported (phowhisper) is simply replaced below
WANT_BACKEND="${ASR_BACKEND_IN:-$OLD_BACKEND}"
if [ -z "$WANT_BACKEND" ] && [ "$PROFILE" = mac ]; then
  if command -v whisper-server >/dev/null 2>&1; then WANT_BACKEND=whisper_cpp
  else echo "Gợi ý: ASR nhanh hơn trên Mac cần whisper-server: brew install whisper-cpp, rồi chạy lại với --asr-backend whisper_cpp"; fi
fi
CPP=0; [ "$WANT_BACKEND" = whisper_cpp ] && CPP=1
CPP_FETCH=0
if [ "$CPP" = 1 ]; then
  ASR_BACKEND_IN=""  # the transformers model below is still downloaded (way back: --asr-backend whisper_turbo)
  CPP_GIVEN="$CPP_MODEL"
  CPP_MODEL="${CPP_MODEL:-$(old ASR_CPP_MODEL)}"
  if [ -n "$CPP_GIVEN" ] && [ ! -f "$CPP_GIVEN" ]; then echo "Không thấy file --asr-cpp-model: $CPP_GIVEN" >&2; exit 2; fi
  if [ -f "$CPP_MODEL" ]; then CPP_MODEL="$(cd "$(dirname "$CPP_MODEL")" && { pwd -W 2>/dev/null || pwd; })/$(basename "$CPP_MODEL")"
  else CPP_MODEL="$ROOT/models/voice/asr-cpp/ggml-large-v3-turbo.bin"; CPP_FETCH=1; fi
  command -v whisper-server >/dev/null 2>&1 || echo "Cảnh báo: chưa có whisper-server trên PATH (macOS: brew install whisper-cpp)"
fi
DEVICE="${DEVICE:-$P_DEVICE}"; TTS="${TTS:-vieneu}"
TTS_BACKEND="${TTS_BACKEND:-$P_TTS_BACKEND}"; PRECISION="${PRECISION:-$P_PRECISION}"

ASR_PATH=""
if [ -n "$ASR_MODEL" ]; then
  case "${ASR_BACKEND_IN:-}" in
    whisper_turbo|"") BACKEND=whisper_turbo ;;
    *) echo "--asr-backend không hợp lệ: $ASR_BACKEND_IN" >&2; exit 2 ;;
  esac
  if [ -d "$ASR_MODEL" ]; then REPO=""; ASR_PATH="$(cd "$ASR_MODEL" && { pwd -W 2>/dev/null || pwd; })"
  else REPO="$ASR_MODEL"; DIR="$(basename "$ASR_MODEL")"; fi
  ASR_LABEL="$ASR_MODEL"; ASR_FLAG="--asr-model $ASR_MODEL"
else
  case "$ASR" in
    whisper-turbo)     REPO=openai/whisper-large-v3-turbo;   BACKEND=whisper_turbo;  DIR=whisper-large-v3-turbo ;;
    *) echo "--asr không hợp lệ: $ASR (model khác: --asr-model)" >&2; exit 2 ;;
  esac
  ASR_LABEL="$ASR"; ASR_FLAG="--asr $ASR"
fi
case "$DEVICE" in auto|cpu|cuda) ;; *) echo "--device không hợp lệ: $DEVICE" >&2; exit 2 ;; esac
case "$TTS" in vieneu|none) ;; *) echo "--tts không hợp lệ: $TTS" >&2; exit 2 ;; esac
case "$PRECISION" in fp32|int8) ;; *) echo "--tts-precision không hợp lệ: $PRECISION" >&2; exit 2 ;; esac
case "$TTS_BACKEND" in onnx|pytorch) ;; *) echo "--tts-backend không hợp lệ: $TTS_BACKEND" >&2; exit 2 ;; esac
[ "$PRECISION" = int8 ] && [ "$VNNI" = 0 ] && echo "Cảnh báo: int8 trên CPU không có VNNI có thể đọc sai (VieNeu docs/streaming.md)"

if [ "$CPP" = 1 ]; then BACKEND=whisper_cpp; ASR_FLAG="$ASR_FLAG --asr-backend whisper_cpp --asr-cpp-model \"$CPP_MODEL\""
else ASR_FLAG="$ASR_FLAG --asr-backend $BACKEND"; fi
# Domain prompt: kept from the same backend's earlier setup, else on for transformers (whisper_cpp sends none).
PROMPT=true; [ "$CPP" = 1 ] && PROMPT=false
[ "$OLD_BACKEND" = "$BACKEND" ] && [ -n "$(old ASR_PROMPT_ENABLED)" ] && PROMPT="$(old ASR_PROMPT_ENABLED)"
echo "Sẽ cài: ASR $ASR_LABEL ($BACKEND) trên $DEVICE · TTS $TTS ($TTS_BACKEND, $PRECISION, $VOICE)"
CMD="bash scripts/setup_voice.sh --yes --profile $PROFILE $ASR_FLAG --device $DEVICE --tts $TTS --tts-backend $TTS_BACKEND --tts-precision $PRECISION --tts-voice \"$VOICE\""
echo "Lệnh tương đương (chạy lại không cần hỏi): $CMD"
if [ "$INTERACTIVE" = 1 ]; then
  printf "Tiếp tục? [Y/n]: "; read -r ok || ok=""
  case "$ok" in n|N|no|NO) echo "Đã dừng."; exit 0 ;; esac
fi


if [ -x .venv/bin/python ]; then PY=.venv/bin/python; elif [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe
else echo "Chưa có .venv: chạy bash scripts/install.sh trước" >&2; exit 1; fi

VOICE_DIR="models/voice"
[ -n "$ASR_PATH" ] || ASR_PATH="$VOICE_DIR/asr/$DIR"
VIENEU_DIR="$VOICE_DIR/VieNeu-TTS"
mkdir -p "$VOICE_DIR/asr"

echo "== 1/5 Thư viện ASR + xử lý giọng đầu vào vào .venv (torch, transformers, av, onnxruntime, scipy)"
if command -v uv >/dev/null 2>&1; then uv pip install --python "$PY" -e '.[asr,voice-frontend]'; else "$PY" -m pip install -e '.[asr,voice-frontend]'; fi

# PyPI torch on Windows is CPU only: take the CUDA build for the gpu profile.
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*)
  if [ "$PROFILE" = gpu ] && [ "$DEVICE" != cpu ] && ! "$PY" -c 'import sys, torch; sys.exit(not torch.cuda.is_available())'; then
    command -v uv >/dev/null 2>&1 || { echo "Cần uv để cài torch CUDA trên Windows" >&2; exit 1; }
    uv pip install --python "$PY" --reinstall-package torch torch --index-url https://download.pytorch.org/whl/cu128
  fi ;;
esac

# Voice input layers (core/voice/stream): DeepFilterNet3 streaming ONNX + Silero VAD, pinned by commit and sha256.
sha256_of() {  # sha256sum (Linux, Git Bash) or shasum (macOS)
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1
}
fetch_model() {  # url, path, sha256
  if [ -e "$2" ] && [ "$(sha256_of "$2")" = "$3" ]; then echo "đã có $2"; return; fi
  mkdir -p "$(dirname "$2")"
  curl -fsSL -o "$2.part" "$1"
  [ "$(sha256_of "$2.part")" = "$3" ] || { rm -f "$2.part"; echo "sai sha256: $1" >&2; exit 1; }
  mv "$2.part" "$2"; echo "đã tải $2"
}
echo "== 1b Model lớp xử lý giọng (DFN3 + Silero, ~18 MB)"
fetch_model "https://huggingface.co/kimtos-labs/denoiser-dfn3/resolve/888f33c41851d7168ae31c3637c323b9e2f3c2a4/denoiser_model.onnx" \
  "$VOICE_DIR/denoise/dfn3_stream.onnx" fe5eb64fa2e4154c83f8e4935e82871c850c154387ee892e0ab65fe179e7d8c9
fetch_model "https://github.com/snakers4/silero-vad/raw/57053ec6ef95ab4704d380e3ff5b98c2f093586c/src/silero_vad/data/silero_vad.onnx" \
  "$VOICE_DIR/vad/silero_vad.onnx" f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31

if [ "$CPP_FETCH" = 1 ]; then
  echo "== 1c Model whisper.cpp (~1,6 GB) → $CPP_MODEL"
  fetch_model "https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-large-v3-turbo.bin" \
    "$CPP_MODEL" 1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69
fi

echo "== 2/5 Model ASR ${REPO:-thư mục local} → $ASR_PATH"
if [ -z "$REPO" ] || [ -e "$ASR_PATH/config.json" ]; then
  echo "đã có, bỏ qua"
else
  "$PY" -c 'import sys; from huggingface_hub import snapshot_download
snapshot_download(sys.argv[1], local_dir=sys.argv[2],
                  allow_patterns=["*.json", "*.txt", "*.bin", "*.safetensors", "*.model", "*.tiktoken"])' "$REPO" "$ASR_PATH"
fi

if [ "$TTS" = vieneu ]; then
  echo "== 3/5 VieNeu-TTS → $VIENEU_DIR"
  [ -e "$VIENEU_DIR/pyproject.toml" ] || git clone --depth 1 https://github.com/pnnbao97/VieNeu-TTS "$VIENEU_DIR"
  command -v uv >/dev/null 2>&1 || { echo "VieNeu-TTS cần uv (https://docs.astral.sh/uv/)" >&2; exit 1; }
  if [ "$TTS_BACKEND" = pytorch ]; then (cd "$VIENEU_DIR" && uv sync --extra cuda); else (cd "$VIENEU_DIR" && uv sync); fi

  echo "== 4/5 Tải trước model TTS (khởi động server một lần rồi tắt)"
  # VieNeu venv python: .venv/Scripts on Windows (Git Bash), .venv/bin on macOS/Linux.
  VIENEU_PY="$VIENEU_DIR/.venv/bin/python"
  [ -x "$VIENEU_PY" ] || VIENEU_PY="$VIENEU_DIR/.venv/Scripts/python.exe"
  PORT=8019 HOST=127.0.0.1 VIENEU_BACKEND="$TTS_BACKEND" VIENEU_PRECISION="$PRECISION" \
    "$VIENEU_PY" -m apps.openai_speech >"$VOICE_DIR/tts-setup.log" 2>&1 &
  TTS_PID=$!
  ok=0
  for _ in $(seq 1 300); do
    if curl -s -m 1 http://127.0.0.1:8019/health >/dev/null 2>&1; then ok=1; break; fi
    kill -0 "$TTS_PID" 2>/dev/null || break
    sleep 1
  done
  kill "$TTS_PID" 2>/dev/null || true
  wait "$TTS_PID" 2>/dev/null || true
  [ "$ok" = 1 ] || { echo "VieNeu không khởi động được, xem $VOICE_DIR/tts-setup.log" >&2; exit 1; }
  echo "TTS sẵn sàng"
else
  echo "== 3/5, 4/5 Bỏ qua TTS (--tts none): agent trả lời bằng chữ"
fi

if [ "$WITH_UI" = 1 ]; then
  echo "== 5/5 UI (pnpm install)"
  if command -v pnpm >/dev/null 2>&1; then pnpm --dir ui install; else echo "Chưa có pnpm: bỏ qua UI (README mục Cài đặt)"; fi
fi

case "$ASR_PATH" in /*|[A-Za-z]:/*) ASR_ABS="$ASR_PATH" ;; *) ASR_ABS="$ROOT/$ASR_PATH" ;; esac
CPP_LINES=""
if [ "$CPP" = 1 ]; then
  CPP_URL="$(old ASR_CPP_URL)"; CPP_CTX="$(old ASR_CPP_AUDIO_CTX)"
  CPP_LINES="ASR_CPP_MODEL=\"$CPP_MODEL\"
ASR_CPP_URL=${CPP_URL:-http://127.0.0.1:8012}
ASR_CPP_AUDIO_CTX=${CPP_CTX:-0}"
fi
[ -f .env.voice ] && cp .env.voice .env.voice.bak
cat > .env.voice <<EOF
# Written by scripts/setup_voice.sh $(date +%Y-%m-%d). Same setup again: $CMD
# Read by scripts/run_voice.sh on top of .env. Machine-specific, not committed.
ASR_BACKEND=$BACKEND
ASR_MODEL_NAME="$ASR_ABS"
ASR_DEVICE=$DEVICE
ASR_PROMPT_ENABLED=$PROMPT
VOICE_TTS=$TTS
VOICE_TTS_DIR="$ROOT/$VIENEU_DIR"
VOICE_TTS_URL=http://127.0.0.1:8011
VOICE_TTS_VOICE="$VOICE"
VIENEU_BACKEND=$TTS_BACKEND
VIENEU_PRECISION=$PRECISION
$CPP_LINES
EOF
echo
echo "Xong. Cấu hình ở .env.voice. Chạy: bash scripts/run_voice.sh  → mở http://localhost:3000/call"
