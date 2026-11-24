"""Chat model for the agent node."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from config.env import load_env_file, optional_env, required_env
from core.llm.settings import get_provider_config


PROVIDERS = ("deepseek", "openai", "vllm")


def provider_name(provider: str | None = None) -> str:
    """`HARNESS_PROVIDER` (deepseek by default) or the given one: deepseek | openai | vllm. One switch for the agent, the
    observer and the extractor unless the runtime config (core/llm) names a model per role."""
    load_env_file()
    name = (provider or optional_env("HARNESS_PROVIDER", "deepseek")).strip().lower()
    if name not in PROVIDERS:
        raise ValueError(f"provider {name!r}: expected deepseek, openai or vllm")
    return name


def observer_choice() -> tuple[str, str]:
    """(provider, model) of the observer: `HARNESS_OBSERVER_PROVIDER` / `HARNESS_OBSERVER_MODEL`, else the agent's.

    The observer labels the turn (intent, questions, policy claims, facts used) that HR, RQR and CCR are computed
    from. On the agent's own model the agent grades itself, and an agent tuned on those numbers learns what its own
    extractor misses. Set another model family for evals (docs/eval/observer-split-2026-11-19.md)."""
    load_env_file()
    provider = provider_name(optional_env("HARNESS_OBSERVER_PROVIDER", "") or None)
    model = optional_env("HARNESS_OBSERVER_MODEL", "") or get_provider_config(provider).model  # type: ignore[arg-type]
    return provider, model


def observer_label() -> str:
    return "/".join(observer_choice())


def observer_is_agent() -> bool:
    """True when the observer runs on the agent's own provider and model (self-labelled metrics)."""
    return observer_label() == model_label()


def build_observer() -> BaseChatModel:
    """Chat model of the observer role (see `observer_choice`)."""
    provider, model = observer_choice()
    return build_model(provider, model)


def model_label(provider: str | None = None, model: str | None = None) -> str:
    """`<provider>/<model>` for logs and traces (no secrets)."""
    name = provider_name(provider)
    return f"{name}/{model or get_provider_config(name).model}"  # type: ignore[arg-type]


def build_model(provider: str | None = None, model: str | None = None) -> BaseChatModel:
    """Chat model behind the agent node: `provider` / `model` when given (runtime config), else `HARNESS_PROVIDER`
    and that provider's `*_MODEL` env.

    deepseek (default): `DEEPSEEK_*` in .env over the OpenAI-compatible API. Thinking mode (`DEEPSEEK_THINKING`,
    default `disabled`): `deepseek-v4-flash` enables it unless told otherwise; while on, the API ignores
    `temperature`.
    openai: `OPENAI_API_KEY` / `OPENAI_MODEL` (default gpt-5.4-mini). Reasoning models take no `temperature`;
    `OPENAI_REASONING_EFFORT` (default `none`: gpt-5.4-mini needs `none` to call tools on chat/completions,
    and a phone call needs the first token fast; gpt-6-luna accepts `low` but answers in 5–20 s).
    Temperature (deepseek): `HARNESS_AGENT_TEMPERATURE` (default 0 — the agent, observer and extractor should
    be repeatable); `DEEPSEEK_TEMPERATURE` 0.3 is for the simulator only (BTC's recommendation for role play).
    """
    name = provider_name(provider)
    cfg = get_provider_config(name)  # type: ignore[arg-type]
    model = model or cfg.model
    if name == "vllm":
        return ChatOpenAI(
            model=model,
            api_key=optional_env("VLLM_API_KEY", "local-vllm") or "local-vllm",
            base_url=optional_env("VLLM_BASE_URL", "http://127.0.0.1:18000/v1"),
            temperature=cfg.temperature,
            max_tokens=cfg.max_output_tokens,
            timeout=float(optional_env("VLLM_TIMEOUT", "120")),
        )
    if name == "openai":
        # gpt-5 / gpt-6 / o-series are reasoning models: no temperature, an effort level instead
        reasoning = not model.startswith(("gpt-4", "gpt-3"))
        kwargs = ({"reasoning_effort": optional_env("OPENAI_REASONING_EFFORT", "none")} if reasoning
                  else {"temperature": float(optional_env("HARNESS_AGENT_TEMPERATURE", "0"))})
        # gpt-4o* refuses a larger max_tokens (400), so a high shared OPENAI_MAX_OUTPUT_TOKENS is clamped for it
        limit = min(cfg.max_output_tokens, 16_384) if model.startswith("gpt-4o") else cfg.max_output_tokens
        return ChatOpenAI(model=model, api_key=required_env(cfg.api_key_env), max_tokens=limit,
                          base_url=optional_env("OPENAI_BASE_URL", None) or None, **kwargs)
    return ChatOpenAI(
        model=model,
        api_key=required_env(cfg.api_key_env),
        base_url=optional_env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        temperature=float(optional_env("HARNESS_AGENT_TEMPERATURE", "0")),
        max_tokens=cfg.max_output_tokens,
        extra_body={"thinking": {"type": optional_env("DEEPSEEK_THINKING", "disabled")}},
    )
