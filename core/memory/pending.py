"""Queue for end-of-call writes that could not reach `mcp-memory` (server down, timeout).

One JSON line per call (`core/mcp/proxies.py: consolidate_payload`), appended by `CallAgent.end_call`,
replayed by `python -m core.memory.sweep --pending`. Messages carry PII tokens only; the address map holds
the real addresses of that call, so the file stays local and is deleted after a successful replay.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from core.mcp.proxies import consolidate_payload

ROOT = Path(__file__).resolve().parents[2]
PENDING_FILE = Path(os.environ.get("MCP_PENDING_CONSOLIDATE", ROOT / "logs" / "pending_consolidate.jsonl"))


def queue_pending(call: dict, path: Path = PENDING_FILE) -> None:
    """Append one consolidate call (kwargs of `consolidate`) to the pending file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(consolidate_payload(**call), ensure_ascii=False) + "\n")


def read_pending(path: Path = PENDING_FILE) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_pending(items: list[dict], path: Path = PENDING_FILE) -> None:
    """Rewrite the file with what is still pending; remove it when empty."""
    if not items:
        path.unlink(missing_ok=True)
        return
    path.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
