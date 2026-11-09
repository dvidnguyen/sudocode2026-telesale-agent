"""Chat model for the agent node."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from config.env import load_env_file, optional_env, required_env
from config.llm_config import get_provider_config


def build_model() -> BaseChatModel:
    """DeepSeek via the OpenAI-compatible API (`DEEPSEEK_*` in .env).

    Thinking mode (`DEEPSEEK_THINKING`, default `disabled`): `deepseek-v4-flash` enables it unless told
    otherwise; while on, the API ignores `temperature`.
    Temperature: `HARNESS_AGENT_TEMPERATURE` (default 0 — the agent, observer and extractor should be
    repeatable); `DEEPSEEK_TEMPERATURE` 0.3 is for the simulator only (BTC's recommendation for role play).
    """
    load_env_file()
    cfg = get_provider_config("deepseek")
    return ChatOpenAI(
        model=cfg.model,
        api_key=required_env(cfg.api_key_env),
        base_url=optional_env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        temperature=float(optional_env("HARNESS_AGENT_TEMPERATURE", "0")),
        max_tokens=cfg.max_output_tokens,
        extra_body={"thinking": {"type": optional_env("DEEPSEEK_THINKING", "disabled")}},
    )
