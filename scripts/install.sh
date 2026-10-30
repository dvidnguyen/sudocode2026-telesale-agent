#!/usr/bin/env bash
# Cài môi trường harness + bật Postgres cho short-term và long-term memory.
# Dùng: bash scripts/install.sh [--no-db] [--test]
#   --no-db  chỉ cài Python, không đụng Docker
#   --test   chạy pytest sau khi cài
# Chạy lại nhiều lần vẫn an toàn: không ghi đè .env, không xoá dữ liệu DB.
set -euo pipefail

cd "$(dirname "$0")/.."

WITH_DB=1
WITH_TEST=0
for arg in "$@"; do
  case "$arg" in
    --no-db) WITH_DB=0 ;;
    --test) WITH_TEST=1 ;;
    *) echo "Tham số không hợp lệ: $arg" >&2; exit 2 ;;
  esac
done

# Git Bash trên Windows để python trong .venv/Scripts, macOS/Linux trong .venv/bin.
venv_python() {
  if [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo .venv/Scripts/python.exe; fi
}

echo "== 1/4 Python venv"
if command -v uv >/dev/null 2>&1; then
  [ -d .venv ] || uv venv .venv --python ">=3.11"
  PY="$(venv_python)"
  uv pip install --python "$PY" -e '.[dev]'
else
  if [ ! -d .venv ]; then
    PYTHON="$(command -v python3 || command -v python)"
    "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
      || { echo "Cần Python >= 3.11 (hoặc cài uv)" >&2; exit 1; }
    "$PYTHON" -m venv .venv
  fi
  PY="$(venv_python)"
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install -e '.[dev]'
fi

echo "== 2/4 .env"
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Đã tạo .env từ .env.example. Điền key (DEEPSEEK_API_KEY...) trước khi chạy agent."
fi
# Chỉ kiểm tra tên biến có mặt, không in giá trị.
for name in HARNESS_POSTGRES_URI DEEPSEEK_API_KEY; do
  grep -qE "^${name}=.+" .env || echo "Cảnh báo: .env chưa có giá trị cho ${name} (xem .env.example)"
done

if [ "$WITH_DB" = 1 ]; then
  echo "== 3/4 Docker: postgres"
  command -v docker >/dev/null 2>&1 || { echo "Chưa cài Docker" >&2; exit 1; }
  docker info >/dev/null 2>&1 || { echo "Docker daemon chưa chạy (mở Docker Desktop rồi chạy lại)" >&2; exit 1; }
  # --remove-orphans: dọn container sqlite-web của bản cũ nếu còn.
  docker compose up -d --wait --remove-orphans

  echo "== 4/4 Tạo bảng short-term (checkpoint) + long-term (core/memory)"
  "$PY" -c "
import asyncio, sys
from config.env import load_env_file
from core.loop.memory import open_stores
load_env_file()
async def main():
    async with open_stores():
        print('OK: Postgres đã sẵn sàng (checkpoint + long-term memory)')
asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop if sys.platform == 'win32' else None)"
else
  echo "== 3-4/4 Bỏ qua Docker (--no-db)"
fi

if [ "$WITH_TEST" = 1 ]; then
  "$PY" -m pytest -q
fi

echo "Xong."
