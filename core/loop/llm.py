"""Chat model for the agent node."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from config.env import load_env_file, optional_env, required_env
from config.llm_config import get_provider_config


def provider_name() -> str:
    """`HARNESS_PROVIDER`: deepseek (default) or openai. One switch for the agent, the observer and the extractor."""
    load_env_file()
    name = optional_env("HARNESS_PROVIDER", "deepseek").strip().lower()
    if name not in ("deepseek", "openai"):
        raise ValueError(f"HARNESS_PROVIDER={name!r}: expected deepseek or openai")
    return name


def model_label() -> str:
    """`<provider>/<model>` for logs and traces (no secrets)."""
    name = provider_name()
    return f"{name}/{get_provider_config(name).model}"  # type: ignore[arg-type]


def build_model() -> BaseChatModel:
    """Chat model behind the agent node, chosen by `HARNESS_PROVIDER`.

    deepseek (default): `DEEPSEEK_*` in .env over the OpenAI-compatible API. Thinking mode (`DEEPSEEK_THINKING`,
    default `disabled`): `deepseek-v4-flash` enables it unless told otherwise; while on, the API ignores
    `temperature`.
    openai: `OPENAI_API_KEY` / `OPENAI_MODEL` (default gpt-5.4-mini). Reasoning models take no `temperature`;
    `OPENAI_REASONING_EFFORT` (default `none`: gpt-5.4-mini needs `none` to call tools on chat/completions,
    and a phone call needs the first token fast; gpt-6-luna accepts `low` but answers in 5–20 s).
    Temperature (deepseek): `HARNESS_AGENT_TEMPERATURE` (default 0 — the agent, observer and extractor should
    be repeatable); `DEEPSEEK_TEMPERATURE` 0.3 is for the simulator only (BTC's recommendation for role play).
    """
    name = provider_name()
    cfg = get_provider_config(name)  # type: ignore[arg-type]
    if name == "openai":
        # gpt-5 / gpt-6 / o-series are reasoning models: no temperature, an effort level instead
        reasoning = not cfg.model.startswith(("gpt-4", "gpt-3"))
        kwargs = ({"reasoning_effort": optional_env("OPENAI_REASONING_EFFORT", "none")} if reasoning
                  else {"temperature": float(optional_env("HARNESS_AGENT_TEMPERATURE", "0"))})
        return ChatOpenAI(model=cfg.model, api_key=required_env(cfg.api_key_env), max_tokens=cfg.max_output_tokens,
                          base_url=optional_env("OPENAI_BASE_URL", None) or None, **kwargs)
    return ChatOpenAI(
        model=cfg.model,
        api_key=required_env(cfg.api_key_env),
        base_url=optional_env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        temperature=float(optional_env("HARNESS_AGENT_TEMPERATURE", "0")),
        max_tokens=cfg.max_output_tokens,
        extra_body={"thinking": {"type": optional_env("DEEPSEEK_THINKING", "disabled")}},
    )
