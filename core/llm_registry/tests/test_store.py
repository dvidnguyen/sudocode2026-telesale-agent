"""Registry tables on a throwaway Postgres schema (skips when unreachable); runtime config needs no DB."""

from __future__ import annotations

import uuid

import psycopg
import pytest

from config.env import load_env_file, optional_env
from core.llm_registry import ConfigStore, ModelStore, RuntimeConfig, init_registry_schema
from core.llm_registry.store import SEED
from core.memory.db import open_pool


@pytest.fixture
async def pool(monkeypatch):
    load_env_file()
    uri = optional_env("HARNESS_POSTGRES_URI", "")
    if not uri:
        pytest.skip("HARNESS_POSTGRES_URI not set")
    schema = f"test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect(uri, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"cannot connect to Postgres: {exc}")
    admin.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in uri else "?"
    try:
        async with open_pool(uri=f"{uri}{sep}options=-csearch_path%3D{schema}") as p:
            await init_registry_schema(p)
            yield p
    finally:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()


async def test_seed_is_idempotent_and_enables_models_whose_provider_has_a_key(pool, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    store = ModelStore(pool)
    assert await store.seed() == len(SEED)
    assert await store.seed() == 0
    rows = {(m["provider"], m["model"]): m for m in await store.list()}
    assert rows[("openai", "gpt-5.4-mini")]["enabled"] is True and rows[("deepseek", "deepseek-chat")]["enabled"] is False
    assert rows[("local", "bge-m3")]["enabled"] is True and rows[("openai", "gpt-4.1-mini")]["price_in"] == 0.40
    gpt = rows[("openai", "gpt-5.4-mini")]
    updated = await store.update(gpt["id"], price_in=0.25, price_out=2.0, enabled=False, source="ignored")
    assert updated["price_in"] == 0.25 and updated["enabled"] is False and updated["source"] == "seed"
    again = await store.add("openai", "gpt-5.4-mini", "chat")  # same key: existing row comes back, nothing duplicated
    assert again["id"] == gpt["id"]
    new = await store.add("openai", "gpt-5.5", "chat", tool_call=True, source="discovered")
    assert new["enabled"] is False and new["source"] == "discovered"


async def test_config_store_round_trips_the_runtime_document(pool):
    store = ConfigStore(pool)
    assert await store.get("runtime") is None
    await store.put("runtime", {"roles": {"agent": {"provider": "openai", "model": "gpt-4.1-mini"}}}, by="an")
    got = await store.get("runtime")
    assert got["value"]["roles"]["agent"]["model"] == "gpt-4.1-mini" and got["updated_by"] == "an"


def test_runtime_config_from_env_and_validation(monkeypatch):
    monkeypatch.setenv("HARNESS_OBSERVER_PROVIDER", "")  # a developer's .env may split the observer (not what this checks)
    monkeypatch.setenv("HARNESS_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.4-mini")
    monkeypatch.setenv("HARNESS_JUDGE", "shadow")
    monkeypatch.setenv("HARNESS_JUDGE_APPROVE", "on")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts-test")
    cfg = RuntimeConfig.from_env()
    assert cfg.model_label() == "openai/gpt-5.4-mini" and cfg.judge.verify == "shadow" and cfg.judge.approve == "on"
    assert cfg.uses("openai", "gpt-5.4-mini") == ["agent", "decider", "observer", "extractor"]
    assert cfg.uses("typesafe", "jev-1.14.0") == ["judge"]
    catalog = [{"provider": "openai", "model": "gpt-5.4-mini", "enabled": True}, {"provider": "typesafe", "model": "jev-1.14.0", "enabled": True},
               {"provider": "openai", "model": "gpt-4.1-mini", "enabled": False}]
    assert cfg.problems(catalog) == []
    # partial document: missing roles fall back to env; a disabled model is refused
    partial = RuntimeConfig.from_dict({"roles": {"observer": {"provider": "openai", "model": "gpt-4.1-mini"}}, "switches": {"filler": False}})
    assert partial.roles["agent"].model == "gpt-5.4-mini" and partial.switches.filler is False
    assert partial.problems(catalog) == ["observer: openai/gpt-4.1-mini chưa có trong danh mục hoặc đang tắt"]
    monkeypatch.delenv("TYPESAFE_API_KEY")
    assert "judge: TYPESAFE_API_KEY chưa có trong .env" in cfg.problems(catalog)
    assert RuntimeConfig.from_dict(cfg.to_dict()).to_dict() == cfg.to_dict()


def test_discovery_keeps_chat_models_and_drops_snapshots_and_media_models():
    from core.llm_registry.providers import chat_like

    names = ["gpt-5.4-mini", "gpt-5.4-mini-2026-03-17", "gpt-4o-mini-tts", "gpt-realtime", "gpt-image-2", "o3", "o3-2025-04-16",
             "gpt-5.3-codex", "text-embedding-3-large", "gpt-5.5"]
    assert chat_like(names) == ["gpt-5.4-mini", "gpt-5.5", "o3"]
