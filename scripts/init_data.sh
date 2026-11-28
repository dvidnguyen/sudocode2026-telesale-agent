#!/usr/bin/env bash
# Initialise the data the system needs, after scripts/install.sh. Safe to run again.
# Postgres + Qdrant (compose.yaml), memory tables, policy index (BGE-M3, ~2 GB download the first time).
# Catalog, promotions, CRM seed and inventory are read straight from BTC-Data-Vong1-TEAMS/ at run time: nothing to load.
set -euo pipefail

cd "$(dirname "$0")/.."
export PYTHONUTF8=1
PY=.venv/bin/python
[ -x "$PY" ] || PY=.venv/Scripts/python.exe
[ -x "$PY" ] || { echo "Chưa có .venv: chạy bash scripts/install.sh trước" >&2; exit 1; }

echo "== 1/3 Docker: postgres + qdrant"
docker compose up -d --wait

echo "== 2/3 Bảng bộ nhớ (checkpoint + long-term)"
"$PY" -c "
import asyncio, sys
from config.env import load_env_file
from core.memory.connect import open_db
load_env_file()
async def main():
    async with open_db():
        print('OK')
asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop if sys.platform == 'win32' else None)"

echo "== 3/3 Index chính sách vào Qdrant (core/knowledge/sparse_colbert/impl/chunks.jsonl)"
"$PY" -m core.knowledge.sparse_colbert.impl.indexer --no-report

echo "Xong. Kiểm tra: $PY scripts/check_env.py --ping"
