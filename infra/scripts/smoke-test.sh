#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
docker compose -f infra/compose/compose.local.yaml exec -T web node - <<'JS'
(async function() {
  for (const path of ["/health", "/ping"]) {
    const res = await fetch("http://127.0.0.1:3000/api/gw"+path);
    if (!res.ok) throw new Error(path+" "+res.status);
    console.log(path, await res.json());
  }
})().catch(e=>{console.error(e);process.exit(1)});
JS
