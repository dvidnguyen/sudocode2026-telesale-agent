"""Providers the company can use: key presence (never the key), base URL, a manual ping and model discovery."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from datetime import datetime

import httpx

from config.env import optional_env

PING_TIMEOUT_S = 8.0


@dataclass(frozen=True)
class Provider:
    name: str
    label: str
    key_env: str | None
    base_url_env: str | None
    default_base: str
    default_model_env: str | None
    default_model: str
    kind: str  # kind of the models it serves: chat | judge | embedding


PROVIDERS: dict[str, Provider] = {
    "openai": Provider("openai", "OpenAI", "OPENAI_API_KEY", "OPENAI_BASE_URL", "https://api.openai.com/v1", "OPENAI_MODEL", "gpt-5.4-mini", "chat"),
    "deepseek": Provider("deepseek", "DeepSeek", "DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "https://api.deepseek.com", "DEEPSEEK_MODEL", "deepseek-v4-flash", "chat"),
    "vllm": Provider("vllm", "vLLM (self-hosted)", "VLLM_API_KEY", "VLLM_BASE_URL", "http://127.0.0.1:18000/v1", "VLLM_MODEL", "Qwen/Qwen2.5-14B-Instruct-AWQ", "chat"),
    "typesafe": Provider("typesafe", "TypeSafe (Jev)", "TYPESAFE_API_KEY", "TYPESAFE_BASE_URL", "https://api.typesafe.ai", "TYPESAFE_MODEL", "jev-1.14.0", "judge"),
    "local": Provider("local", "Local (máy này)", None, None, "", None, "bge-m3", "embedding"),
}
CHAT_PREFIXES = ("gpt-", "o1", "o3", "o4", "deepseek")  # OpenAI lists embeddings, audio, images too: keep the chat ones
NOT_CHAT = ("audio", "image", "realtime", "transcribe", "tts", "whisper", "diarize", "search", "codex", "live", "embedding", "moderation")
DATED_RX = re.compile(r"-\d{4}-\d{2}-\d{2}$")  # "gpt-5.4-mini-2026-03-17": a snapshot of a model already listed


def chat_like(names: list[str]) -> list[str]:
    """Chat models worth adding to the catalog: chat prefixes, no audio / image / realtime families, no dated snapshots."""
    return sorted(n for n in set(names) if n.startswith(CHAT_PREFIXES) and not any(x in n for x in NOT_CHAT) and not DATED_RX.search(n))


def has_key(name: str) -> bool:
    p = PROVIDERS[name]
    return p.key_env is None or name == "vllm" or bool(os.environ.get(p.key_env, "").strip())


def base_url(name: str) -> str:
    p = PROVIDERS[name]
    return optional_env(p.base_url_env, p.default_base) if p.base_url_env else p.default_base


def status(name: str) -> dict:
    """What the UI shows about a provider: no secrets."""
    p = PROVIDERS[name]
    return {"name": p.name, "label": p.label, "kind": p.kind, "has_key": has_key(name), "base_url": base_url(name),
            "default_model": optional_env(p.default_model_env, p.default_model) if p.default_model_env else p.default_model}


async def _openai_compatible_models(name: str) -> list[str]:
    p = PROVIDERS[name]
    key = os.environ.get(p.key_env or "", "")
    async with httpx.AsyncClient(timeout=PING_TIMEOUT_S) as client:
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        r = await client.get(f"{base_url(name).rstrip('/')}/models", headers=headers)
        r.raise_for_status()
        data = r.json().get("data") or []
    names = [str(m.get("id")) for m in data if m.get("id")]
    return sorted(set(names)) if name == "vllm" else chat_like(names) or sorted(set(names))


async def _typesafe_models() -> list[str]:
    from typesafe_sdk import AsyncTypeSafeClient  # lazy: only when the judge provider is checked

    async with AsyncTypeSafeClient(timeout=PING_TIMEOUT_S) as client:
        return sorted(m.name for m in (await client.models.list()).models)


async def ping(name: str) -> dict:
    """Reach the provider once (a models listing: cheap, no tokens) → {ok, ms, at, error, models}."""
    started = time.perf_counter()
    at = datetime.now().isoformat(timespec="seconds")
    if name not in PROVIDERS:
        return {"ok": False, "ms": 0, "at": at, "error": "unknown_provider", "models": []}
    if not has_key(name):
        return {"ok": False, "ms": 0, "at": at, "error": "no_key", "models": []}
    try:
        if name == "local":
            models = [PROVIDERS[name].default_model]
        elif name == "typesafe":
            models = await _typesafe_models()
        else:
            models = await _openai_compatible_models(name)
    except Exception as exc:  # network, auth, 5xx: shown to the operator, never raised
        return {"ok": False, "ms": round((time.perf_counter() - started) * 1000), "at": at, "error": f"{type(exc).__name__}: {str(exc)[:160]}", "models": []}
    return {"ok": True, "ms": round((time.perf_counter() - started) * 1000), "at": at, "error": None, "models": models}
