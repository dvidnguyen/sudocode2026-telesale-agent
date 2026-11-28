#!/usr/bin/env bash
# Set up the harness env and start Postgres for short-term + long-term memory.
# Usage: bash scripts/install.sh [--no-db] [--test]
#   --no-db  Python only, skip Docker
#   --test   run pytest after install
# Idempotent: never overwrites .env or deletes DB data.
set -euo pipefail

cd "$(dirname "$0")/.."
export PYTHONUTF8=1  # Windows: Vietnamese output in pipes and log files

WITH_DB=1
WITH_TEST=0
for arg in "$@"; do
  case "$arg" in
    --no-db) WITH_DB=0 ;;
    --test) WITH_TEST=1 ;;
    *) echo "Tham số không hợp lệ: $arg" >&2; exit 2 ;;
  esac
done

# Python path: .venv/Scripts on Windows (Git Bash), .venv/bin on macOS/Linux.
venv_python() {
  if [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo .venv/Scripts/python.exe; fi
}

echo "== 1/4 Python venv"
if command -v uv >/dev/null 2>&1; then
  [ -d .venv ] || uv venv .venv --python ">=3.11"
  PY="$(venv_python)"
  uv pip install --python "$PY" -e '.[dev,rag]'
else
  if [ ! -d .venv ]; then
    PYTHON="$(command -v python3 || command -v python)"
    "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
      || { echo "Cần Python >= 3.11 (hoặc cài uv)" >&2; exit 1; }
    "$PYTHON" -m venv .venv
  fi
  PY="$(venv_python)"
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install -e '.[dev,rag]'
fi

echo "== 2/4 .env"
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Đã tạo .env từ .env.example. Chọn HARNESS_PROVIDER, điền key của provider đó (README mục 2) rồi chạy scripts/check_env.py."
fi
# Checks variable names only; never prints values. Full check (keys in use, services): scripts/check_env.py
provider="$(grep -E '^HARNESS_PROVIDER=' .env | head -1 | cut -d= -f2 | tr -d '[:space:]')"
case "${provider:-deepseek}" in openai) key=OPENAI_API_KEY ;; *) key=DEEPSEEK_API_KEY ;; esac
for name in HARNESS_POSTGRES_URI "$key"; do
  grep -qE "^${name}=.+" .env || echo "Cảnh báo: .env chưa có giá trị cho ${name} (README mục 2)"
done

if [ "$WITH_DB" = 1 ]; then
  echo "== 3/4 Docker: postgres + qdrant (compose.yaml)"
  command -v docker >/dev/null 2>&1 || { echo "Chưa cài Docker" >&2; exit 1; }
  docker info >/dev/null 2>&1 || { echo "Docker daemon chưa chạy (mở Docker Desktop rồi chạy lại)" >&2; exit 1; }
  # --remove-orphans: removes the old sqlite-web container if present.
  docker compose up -d --wait --remove-orphans

  echo "== 4/4 Tạo bảng short-term (checkpoint) + long-term (core/memory)"
  "$PY" -c "
import asyncio, sys
from config.env import load_env_file
from core.memory.connect import open_db
load_env_file()
async def main():
    async with open_db():
        print('OK: Postgres đã sẵn sàng (checkpoint + long-term memory)')
asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop if sys.platform == 'win32' else None)"
else
  echo "== 3-4/4 Bỏ qua Docker (--no-db)"
fi

if [ "$WITH_TEST" = 1 ]; then
  "$PY" -m pytest -q
fi

echo "Xong. Tiếp theo: điền key vào .env, rồi bash scripts/init_data.sh"
