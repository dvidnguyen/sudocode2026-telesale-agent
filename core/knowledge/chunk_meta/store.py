"""Metadata over the chunks: list, seed from file names + changelog, edit."""

from __future__ import annotations

from datetime import date
from typing import Any

from psycopg_pool import AsyncConnectionPool

from core.knowledge.chunk_meta.chunks import load_chunks
from core.knowledge.chunk_meta.db import STATUSES
from core.knowledge.retriever import INTERNAL, RESTRICTED, SUPERSEDED
from core.knowledge.versions import changes

EDITABLE = ("status", "effective_from", "effective_to", "rewrite_text", "note")


def _iso(v: Any) -> Any:
    return v.isoformat() if isinstance(v, date) else v


def _row(r: dict) -> dict:
    out = dict(r)
    for k in ("effective_from", "effective_to"):
        out[k] = _iso(out.get(k))
    if out.get("updated_at") is not None:
        out["updated_at"] = out["updated_at"].isoformat(timespec="seconds")
    return out


def seed_meta(chunk: dict) -> dict:
    """What the harness infers today, made explicit: status from the file name, dates from the changelog entries that
    concern the file, the KM-06 rewrite from `knowledge.RESTRICTED`."""
    source = chunk.get("source_file") or ""
    status = "noi_bo" if INTERNAL in source else "het_hieu_luc" if SUPERSEDED in source else "hieu_luc"
    dates = sorted(c.effective for c in changes() if c.concerns([chunk]) and c.chunk_id != chunk["chunk_id"])
    meta: dict = {"status": status, "effective_from": None, "effective_to": None, "rewrite_text": RESTRICTED.get(chunk["chunk_id"]), "note": None}
    if dates:
        if status == "het_hieu_luc":
            meta["effective_to"] = dates[0]
            meta["note"] = f"hết hiệu lực từ {dates[0].strftime('%d/%m/%Y')} theo changelog"
        else:
            meta["effective_from"] = dates[-1]
    return meta


class KbStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def list_meta(self) -> dict[str, dict]:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT * FROM kb_chunk_meta")
            return {r["chunk_id"]: _row(r) for r in await cur.fetchall()}

    async def upsert(self, chunk_id: str, by: str | None = None, source: str = "manual", **fields: Any) -> dict:
        changes_ = {k: v for k, v in fields.items() if k in EDITABLE}
        if "status" in changes_ and changes_["status"] not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        cols = ["chunk_id", *changes_, "source", "updated_by"]
        vals = [chunk_id, *changes_.values(), source, by]
        updates = ", ".join(f"{k}=EXCLUDED.{k}" for k in [*changes_, "source", "updated_by"]) + ", updated_at=now()"
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                f"INSERT INTO kb_chunk_meta ({', '.join(cols)}) VALUES ({', '.join('%s' for _ in cols)}) "
                f"ON CONFLICT (chunk_id) DO UPDATE SET {updates} RETURNING *", vals)
            return _row(await cur.fetchone())

    async def seed(self) -> int:
        """Rows for chunks whose seed metadata says anything (status, dates or rewrite); existing rows untouched."""
        have = await self.list_meta()
        n = 0
        for chunk in load_chunks():
            if chunk["chunk_id"] in have:
                continue
            meta = seed_meta(chunk)
            if meta["status"] == "hieu_luc" and not meta["effective_from"] and not meta["rewrite_text"]:
                continue
            await self.upsert(chunk["chunk_id"], source="seed", **meta)
            n += 1
        return n

    async def docs(self) -> list[dict]:
        """Every chunk with its metadata (defaults for chunks without a row)."""
        meta = await self.list_meta()
        out = []
        for chunk in load_chunks():
            m = meta.get(chunk["chunk_id"]) or {"status": "hieu_luc", "effective_from": None, "effective_to": None,
                                                 "rewrite_text": None, "note": None, "source": None, "updated_at": None, "updated_by": None}
            out.append({**chunk, **{k: m.get(k) for k in ("status", "effective_from", "effective_to", "rewrite_text", "note", "source", "updated_at", "updated_by")}})
        return out
