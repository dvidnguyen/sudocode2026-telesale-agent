#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
docker compose -f infra/compose/compose.local.yaml up -d --build --wait "$@"
bash infra/scripts/smoke-test.sh
