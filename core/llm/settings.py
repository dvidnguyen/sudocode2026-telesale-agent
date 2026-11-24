from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

from config.env import int_env, list_env, number_env, optional_env

ProviderName = Literal["openai", "openai2", "deepseek", "vllm"]
LLMRole = Literal["customer", "agent"]


@dataclass(frozen=True)
class ProviderConfig:
    provider: ProviderName
    api_key_env: str
    model: str
    # None = temperature not sent (required for reasoning models such as gpt-5).
    temperature: float | None
    max_output_tokens: int


def get_provider_config(provider: ProviderName) -> ProviderConfig:
    configs: dict[ProviderName, ProviderConfig] = {
        "openai": ProviderConfig(
            provider="openai",
            api_key_env="OPENAI_API_KEY",
            model=optional_env("OPENAI_MODEL", "gpt-5.4-mini"),
            temperature=_optional_temperature("OPENAI_TEMPERATURE", 0.3),
            max_output_tokens=int_env("OPENAI_MAX_OUTPUT_TOKENS", 2000),
        ),
        # Second OpenAI key, same model: the two keys take turns per session (customer on one, agent on the other).
        "openai2": ProviderConfig(
            provider="openai2",
            api_key_env="OPENAI_API_KEY1_tmp",
            model=optional_env("OPENAI_MODEL", "gpt-5.4-mini"),
            temperature=_optional_temperature("OPENAI_TEMPERATURE", 0.3),
            max_output_tokens=int_env("OPENAI_MAX_OUTPUT_TOKENS", 2000),
        ),
        "deepseek": ProviderConfig(
            provider="deepseek",
            api_key_env="DEEPSEEK_API_KEY",
            model=optional_env("DEEPSEEK_MODEL", "deepseek-v4-flash"),
            temperature=_optional_temperature("DEEPSEEK_TEMPERATURE", 0.3),
            max_output_tokens=int_env("DEEPSEEK_MAX_OUTPUT_TOKENS", 2000),
        ),
        "vllm": ProviderConfig(
            provider="vllm",
            api_key_env="VLLM_API_KEY",
            model=optional_env("VLLM_MODEL", "Qwen/Qwen2.5-14B-Instruct-AWQ"),
            temperature=_optional_temperature("VLLM_TEMPERATURE", number_env("HARNESS_AGENT_TEMPERATURE", 0.0)),
            max_output_tokens=int_env("VLLM_MAX_OUTPUT_TOKENS", 512),
        ),
    }
    return configs[provider]


def _optional_temperature(name: str, default: float) -> float | None:
    # Variable present but empty (OPENAI_TEMPERATURE=) = temperature not sent.
    if name in os.environ and not os.environ[name].strip():
        return None
    return number_env(name, default)


def get_role_provider_sequence(role: LLMRole) -> list[ProviderName]:
    env_name = (
        "SIM_CUSTOMER_PROVIDER_SEQUENCE"
        if role == "customer"
        else "SIM_AGENT_PROVIDER_SEQUENCE"
    )
    fallback: list[str] = ["openai", "deepseek"] if role == "customer" else ["deepseek", "openai"]
    providers = list_env(env_name, fallback)

    unsupported = [provider for provider in providers if provider not in {"openai", "openai2", "deepseek"}]
    if unsupported:
        raise RuntimeError(
            f"Unsupported provider(s) in {env_name}: {unsupported}. Expected openai, openai2 or deepseek."
        )

    return providers  # type: ignore[return-value]
