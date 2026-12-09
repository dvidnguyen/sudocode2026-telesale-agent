"""Catalog and config documents over the registry tables."""

from __future__ import annotations

import json
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from core.llm.providers import PROVIDERS, has_key
from core.memory.db import new_id

# First fill of the catalog: the models this harness has actually run. Prices stay NULL unless a source is known.
SEED: tuple[dict, ...] = (
    {"provider": "deepseek", "model": "deepseek-chat", "kind": "chat", "tool_call": True},
    {"provider": "deepseek", "model": "deepseek-v4-flash", "kind": "chat", "tool_call": True},
    {"provider": "openai", "model": "gpt-5.4-mini", "kind": "chat", "tool_call": True},
    {"provider": "openai", "model": "gpt-5.4", "kind": "chat", "tool_call": True},
    {"provider": "openai", "model": "gpt-4.1-mini", "kind": "chat", "tool_call": True, "price_in": 0.40, "price_out": 1.60,
     "note": "giá OpenAI 2026-11-12 (eval/runners/cost.py)"},
    {"provider": "openai", "model": "gpt-4o-mini", "kind": "chat", "tool_call": True, "price_in": 0.15, "price_out": 0.60,
     "note": "giá OpenAI API tiêu chuẩn, USD/1M tokens; xem https://developers.openai.com/api/docs/pricing"},
    {"provider": "vllm", "model": "Qwen/Qwen2.5-14B-Instruct-AWQ", "kind": "chat", "tool_call": True},
    {"provider": "typesafe", "model": "jev-1.14.0", "kind": "judge", "tool_call": False},
    {"provider": "local", "model": "bge-m3", "kind": "embedding", "tool_call": False, "note": "encoder RAG chạy trên máy"},
)
PATCHABLE = ("price_in", "price_out", "tool_call", "enabled", "note")


def _row(r: dict) -> dict:
    out = dict(r)
    for k in ("price_in", "price_out"):
        out[k] = float(out[k]) if out.get(k) is not None else None
    for k in ("created_at", "updated_at"):
        if out.get(k) is not None:
            out[k] = out[k].isoformat(timespec="seconds")
    return out


class ModelStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def list(self) -> list[dict]:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT * FROM llm_models ORDER BY provider, model")
            return [_row(r) for r in await cur.fetchall()]

    async def get(self, model_id: str) -> dict | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT * FROM llm_models WHERE id=%s", (model_id,))
            r = await cur.fetchone()
            return _row(r) if r else None

    async def add(self, provider: str, model: str, kind: str, tool_call: bool = False, source: str = "manual",
                  enabled: bool = False, price_in: float | None = None, price_out: float | None = None, note: str | None = None) -> dict:
        """Insert, or return the existing row for (provider, model)."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "INSERT INTO llm_models (id, provider, model, kind, tool_call, price_in, price_out, enabled, source, note) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (provider, model) DO UPDATE SET updated_at = llm_models.updated_at "
                "RETURNING *",
                (new_id(), provider, model, kind, tool_call, price_in, price_out, enabled, source, note))
            return _row(await cur.fetchone())

    async def update(self, model_id: str, **fields: Any) -> dict | None:
        changes = {k: v for k, v in fields.items() if k in PATCHABLE}
        if not changes:
            return await self.get(model_id)
        sets = ", ".join(f"{k}=%s" for k in changes) + ", updated_at=now()"
        async with self.pool.connection() as conn:
            cur = await conn.execute(f"UPDATE llm_models SET {sets} WHERE id=%s RETURNING *", (*changes.values(), model_id))
            r = await cur.fetchone()
            return _row(r) if r else None

    async def seed(self) -> int:
        """Insert missing seed rows and backfill known prices without replacing manually edited values."""
        n = 0
        existing = {(m["provider"], m["model"]): m for m in await self.list()}
        for row in SEED:
            key = (row["provider"], row["model"])
            current = existing.get(key)
            if current:
                # Older installations already have the model row, so INSERT-only seeding left its price NULL.
                # Preserve any explicit catalog price and only fill fields that are still unknown.
                patch = {k: row[k] for k in ("price_in", "price_out", "note")
                         if row.get(k) is not None and current.get(k) is None}
                if patch:
                    await self.update(current["id"], **patch)
                continue
            await self.add(row["provider"], row["model"], row["kind"], row.get("tool_call", False), source="seed",
                           enabled=has_key(row["provider"]) and row["provider"] in PROVIDERS,
                           price_in=row.get("price_in"), price_out=row.get("price_out"), note=row.get("note"))
            n += 1
        return n


class ConfigStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def get(self, key: str) -> dict | None:
        """{"value", "updated_at", "updated_by"} or None."""
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT value, updated_at, updated_by FROM app_config WHERE key=%s", (key,))
            r = await cur.fetchone()
            if not r:
                return None
            value = r["value"] if isinstance(r["value"], dict) else json.loads(r["value"])
            return {"value": value, "updated_at": r["updated_at"].isoformat(timespec="seconds"), "updated_by": r["updated_by"]}

    async def put(self, key: str, value: dict, by: str | None = None) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO app_config (key, value, updated_by) VALUES (%s, %s, %s) "
                "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=now(), updated_by=EXCLUDED.updated_by",
                (key, Jsonb(value), by))
