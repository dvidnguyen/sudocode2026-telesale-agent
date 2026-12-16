"""Settings of the shop whose data the agent runs on: optional `shop.json` in the data root (`SIM_DATA_ROOT`).

The BTC package has none, so every default below is the BTC behaviour. Keys, all optional:
- `rag_collection`: Qdrant collection of this shop's policy index.
- `profile_facts`: {key: {"ttl_days", "label", "describe", "values"?, "reask"?}} remembered on top of the BTC facts.
- `drop_facts`: BTC facts that make no sense for this shop (room area for cosmetics).
Read at import time by the modules that use it: export `SIM_DATA_ROOT` in the shell, not only in `.env`.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from core.btc.mock_tools import btc_dir

SHOP_FILE = "shop.json"


@lru_cache(maxsize=1)
def shop() -> dict:
    path = btc_dir() / SHOP_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def profile_facts() -> dict[str, dict]:
    return shop().get("profile_facts") or {}


def with_shop_facts(ttl_days: dict[str, int | None]) -> dict[str, int | None]:
    """Profile keys → days valid, for this shop."""
    drop = set(shop().get("drop_facts") or ())
    return {k: v for k, v in ttl_days.items() if k not in drop} | {k: f.get("ttl_days") for k, f in profile_facts().items()}


def fact_labels() -> dict[str, str]:
    return {k: f["label"] for k, f in profile_facts().items()}


def fact_notes() -> str:
    """How to fill the shop's own facts, appended to the key list of the extractor prompts; "" for BTC."""
    return "".join(f"\n  {k}: {f['describe']}" for k, f in profile_facts().items())


def rag_collection(default: str) -> str:
    return shop().get("rag_collection") or default


def index_file(default: Path) -> Path:
    """Chunks of the policy index: inside the data root for a shop with its own collection."""
    return btc_dir() / ".index" / "chunks.jsonl" if shop().get("rag_collection") else default


def approved_dir(default: Path) -> Path:
    """Approved C.5 documents belong to one shop; the BTC ones must not enter another shop's index."""
    return btc_dir() / "approved" if shop().get("rag_collection") else default
