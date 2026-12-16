"""The policy chunks as the RAG ingest wrote them (`## [XX-nn]` sections of the 14 BTC policy files)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from config.env import optional_env
from core.btc.shop import index_file

DEFAULT_CHUNKS = index_file(Path(__file__).resolve().parents[1] / "sparse_colbert" / "impl" / "chunks.jsonl")


def chunks_path() -> Path:
    return Path(optional_env("HARNESS_KB_CHUNKS", str(DEFAULT_CHUNKS)))


@lru_cache(maxsize=1)
def load_chunks() -> tuple[dict, ...]:
    """[{chunk_id, source_file, source_note, title, text}] in file order; empty when the ingest never ran."""
    path = chunks_path()
    if not path.exists():
        return ()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return tuple(rows)
