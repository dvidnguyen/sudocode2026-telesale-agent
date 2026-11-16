#!/usr/bin/env bash
# Download the team ASR audio (one WAV per line of manifest.jsonl, VieNeu-TTS, 48 kHz) from the public Hugging Face dataset
# dvidnguyen/sudocode2026-asr-audio into BTC-Data-Vong1-TEAMS/data/asr_team/audio/, next to ground_truth.json.
# No login needed. Safe to run again: files already there are skipped.
# Usage: bash scripts/download_asr_audio.sh [DEST_DIR]
#   ASR_AUDIO_REVISION=<sha>  pick another revision (default: the one matching ground_truth.json)
set -euo pipefail

cd "$(dirname "$0")/.."

REPO="dvidnguyen/sudocode2026-asr-audio"
REV="${ASR_AUDIO_REVISION:-dd82195}"   # VieNeu-TTS audio matching ground_truth.json (v1 ZeroTTS: 7d087c0)
DEST="${1:-BTC-Data-Vong1-TEAMS/data/asr_team}"
EXPECTED=$(grep -c . BTC-Data-Vong1-TEAMS/data/asr_team/manifest.jsonl)  # sessions the labels in git expect

# The Hugging Face CLI: the repo venv first, then one on PATH, then a throwaway one through uvx.
if [ -x .venv/bin/hf ]; then
  HF=(.venv/bin/hf)
elif command -v hf >/dev/null 2>&1; then
  HF=(hf)
elif command -v uvx >/dev/null 2>&1; then
  HF=(uvx --from "huggingface_hub>=1" hf)
else
  echo "Không tìm thấy Hugging Face CLI. Cài một trong hai:" >&2
  echo "  uv pip install --python .venv/bin/python huggingface_hub   (hoặc: pip install -U huggingface_hub)" >&2
  exit 1
fi

echo "== Tải audio ASR: $REPO@$REV → $DEST/audio/"
"${HF[@]}" download "$REPO" --repo-type dataset --revision "$REV" --include "audio/*" --local-dir "$DEST"

COUNT=$(find "$DEST/audio" -maxdepth 1 -name 'S*.wav' | wc -l | tr -d ' ')
if [ "$COUNT" -ne "$EXPECTED" ]; then
  echo "!! Có $COUNT file WAV, cần $EXPECTED. Chạy lại lệnh (file đã tải sẽ được bỏ qua)." >&2
  exit 1
fi
echo "== Xong: $COUNT file WAV trong $DEST/audio/"
