#!/usr/bin/env bash
# Setup script for GPU environment (Ubuntu / Debian / CentOS Linux)
# Repo: sudocode2026-telesale-agent (SUDO CODE 2026)
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"

echo "=========================================================="
echo "  THIẾT LẬP MÔI TRƯỜNG CHẠY GPU CHO TELESALE AGENT"
echo "=========================================================="

# 1. Kiểm tra GPU NVIDIA
echo "==> [1/7] Kiểm tra GPU NVIDIA..."
if ! command -v nvidia-smi >/dev/null 2>&1; then
    echo "LỖI: Không tìm thấy lệnh 'nvidia-smi'. Hãy cài đặt NVIDIA Driver trước khi chạy script này." >&2
    exit 1
fi
nvidia-smi
echo "GPU NVIDIA đã sẵn sàng."

# 2. Cài đặt các gói hệ thống cần thiết (nếu có quyền sudo)
echo "==> [2/7] Kiểm tra và cài đặt công cụ cần thiết (ffmpeg, curl, git, uv, docker, pnpm)..."
if command -v apt-get >/dev/null 2>&1; then
    if [ "$(id -u)" -eq 0 ]; then
        apt-get update && apt-get install -y curl git ffmpeg build-essential
    elif sudo -n true 2>/dev/null; then
        sudo apt-get update && sudo apt-get install -y curl git ffmpeg build-essential
    fi
fi

# Cài đặt uv nếu chưa có
if ! command -v uv >/dev/null 2>&1; then
    echo "Đang cài đặt uv (Astral)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi
echo "uv: $(uv --version)"

# Cài đặt Node.js & pnpm cho Web UI nếu chưa có
if ! command -v pnpm >/dev/null 2>&1; then
    if command -v npm >/dev/null 2>&1; then
        npm install -g pnpm || true
    fi
fi

# 3. Khởi tạo Python venv và cài đặt thư viện
echo "==> [3/7] Tạo môi trường Python venv (Python 3.12)..."
[ -d .venv ] || uv venv .venv --python 3.12  # the cu124 torch wheels stop at Python 3.13
PY="$ROOT/.venv/bin/python"
"$PY" -c 'import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 13))' \
    || { echo ".venv đang dùng $("$PY" -V), torch CUDA 12.4 cần Python 3.11–3.13: xoá thư mục .venv rồi chạy lại" >&2; exit 1; }

echo "==> [4/7] Cài đặt PyTorch với hỗ trợ CUDA & Dependencies (dev + asr)..."
# Cài đặt torch CUDA 12.4
uv pip install --python "$PY" torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
# Cài đặt dependencies của repo
uv pip install --python "$PY" -e '.[dev,asr]'

# Kiểm tra PyTorch CUDA
"$PY" -c "
import torch
print(f'PyTorch version: {torch.__version__}')
print(f'CUDA available: {torch.cuda.is_available()}')
if torch.cuda.is_available():
    print(f'Device name: {torch.cuda.get_device_name(0)}')
    print(f'Device count: {torch.cuda.device_count()}')
else:
    print('CẢNH BÁO: PyTorch chưa nhận diện được CUDA!')
"

# 4. Cấu hình .env
echo "==> [5/7] Thiết lập file .env..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "Đã tạo .env từ .env.example. Vui lòng điền API key (DeepSeek / OpenAI / Gemini) vào .env."
else
    echo ".env đã tồn tại."
fi

# 5. Khởi động Docker containers (Postgres 17 + Qdrant)
echo "==> [6/7] Khởi động Docker (Postgres 17 + Qdrant)..."
if command -v docker >/dev/null 2>&1; then
    docker compose up -d --wait || echo "Cảnh báo: docker compose gặp lỗi hoặc chưa có quyền sudo/docker group."
    # Khởi tạo DB tables
    "$PY" -c "
import asyncio, sys
from config.env import load_env_file
from core.memory.connect import open_db
load_env_file()
async def main():
    try:
        async with open_db():
            print('OK: Postgres đã sẵn sàng (checkpoint + long-term memory).')
    except Exception as e:
        print(f'Cảnh báo kết nối DB: {e}')
asyncio.run(main())" || true
else
    echo "Cảnh báo: Docker chưa được cài đặt hoặc chưa chạy. Hãy khởi động Docker để dùng bộ nhớ và RAG."
fi

# 6. Thiết lập Voice & ASR/TTS trên GPU
echo "==> [7/7] Thiết lập Voice Models trên GPU (Whisper large-v3-turbo CUDA + VieNeu PyTorch CUDA)..."
bash scripts/setup_voice.sh --yes \
    --profile gpu \
    --asr whisper-turbo \
    --device cuda \
    --tts vieneu \
    --tts-backend pytorch \
    --tts-precision fp32 \
    --tts-voice "Xuân Vĩnh"

echo ""
echo "=========================================================="
echo "  HOÀN TẤT THIẾT LẬP MÔI TRƯỜNG GPU THÀNH CÔNG!"
echo "=========================================================="
echo "Các bước tiếp theo:"
echo "1. Mở file .env và điền API key (ví dụ: DEEPSEEK_API_KEY hoặc OPENAI_API_KEY):"
echo "   nano .env"
echo "2. Kiểm tra môi trường:"
echo "   .venv/bin/python scripts/check_env.py --ping"
echo "3. Chạy hệ thống Voice Call (ASR + VieNeu TTS + Gateway + Web UI):"
echo "   bash scripts/run_voice.sh"
echo "   (Truy cập http://<IP_SERVER>:3000/call hoặc port forward)"
echo "4. Hoặc test trực tiếp trên terminal:"
echo "   .venv/bin/harness-chat --phone 0901234567"
echo "=========================================================="
