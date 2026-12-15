#!/usr/bin/env bash
# Startup initializes missing tables and the first index only.
set -euo pipefail
cd "$(dirname "$0")/../.."
docker compose -f infra/compose/compose.local.yaml up -d --build --wait postgres application-api rag
docker compose -f infra/compose/compose.local.yaml run -T --rm --no-deps agent-runtime python - <<'PY'
import asyncio
from core.memory.connect import open_db
async def init():
    async with open_db():
        print("OK")
asyncio.run(init())
PY
