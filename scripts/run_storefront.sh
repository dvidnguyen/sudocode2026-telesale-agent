#!/usr/bin/env bash
# Website of the BTC shop with the real agent: http://localhost:8020/cua-hang/
#   scripts/run_storefront.sh            (docker compose up -d --wait first)
#   ZALO=1 scripts/run_storefront.sh     also answer the Zalo bot; stop any other gateway that uses the same token
# Own database, so demo orders never reach the team's data. DeepSeek unless the shell says otherwise.
set -euo pipefail
cd "$(dirname "$0")/.."
BASE_URI="$(grep '^HARNESS_POSTGRES_URI=' .env | cut -d= -f2- | tr -d "\"'")"
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '"'btc_shop'"'" | grep -q 1 || createdb -U "$POSTGRES_USER" btc_shop'
export HARNESS_POSTGRES_URI="${BASE_URI%/*}/btc_shop" SIM_DATA_ROOT=BTC-Data-Vong1-TEAMS
export HARNESS_STOREFRONT_DIR="$PWD/storefront/web" API_PORT="${API_PORT:-8020}" LANGSMITH_TRACING=false
export HARNESS_PROVIDER="${HARNESS_PROVIDER:-deepseek}"
export HARNESS_OBSERVER_PROVIDER="${HARNESS_OBSERVER_PROVIDER:-$HARNESS_PROVIDER}"
export GOOGLE_CALENDAR_ID= GOOGLE_PRICE_SHEET_ID= GOOGLE_SERVICE_ACCOUNT_KEY=
[ "${ZALO:-}" = 1 ] || export ZALO_BOT_TOKEN=
exec .venv/bin/harness-api
