from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

from telesale_sim.config.env import int_env, list_env, number_env, optional_env

ProviderName = Literal["openai", "deepseek", "gemini"]
LLMRole = Literal["customer", "agent"]


@dataclass(frozen=True)
class ProviderConfig:
    provider: ProviderName
    api_key_env: str
    model: str
    # None = không gửi temperature (bắt buộc với model reasoning như gpt-5).
    temperature: float | None
    max_output_tokens: int


def get_provider_config(provider: ProviderName) -> ProviderConfig:
    configs: dict[ProviderName, ProviderConfig] = {
        "openai": ProviderConfig(
            provider="openai",
            api_key_env="OPENAI_API_KEY",
            model=optional_env("OPENAI_MODEL", "gpt-6-luna"),
            temperature=_optional_temperature("OPENAI_TEMPERATURE", 0.1),
            max_output_tokens=int_env("OPENAI_MAX_OUTPUT_TOKENS", 2000),
        ),
        "deepseek": ProviderConfig(
            provider="deepseek",
            api_key_env="DEEPSEEK_API_KEY",
            model=optional_env("DEEPSEEK_MODEL", "deepseek-v4-flash"),
            temperature=_optional_temperature("DEEPSEEK_TEMPERATURE", 0.1),
            max_output_tokens=int_env("DEEPSEEK_MAX_OUTPUT_TOKENS", 2000),
        ),
        "gemini": ProviderConfig(
            provider="gemini",
            api_key_env="GEMINI_API_KEY",
            model=optional_env("GEMINI_MODEL", "gemini-3.8-flash"),
            temperature=_optional_temperature("GEMINI_TEMPERATURE", 0.1),
            max_output_tokens=int_env("GEMINI_MAX_OUTPUT_TOKENS", 2000),
        ),
    }
    return configs[provider]


def _optional_temperature(name: str, default: float) -> float | None:
    # Biến có mặt nhưng để trống (OPENAI_TEMPERATURE=) nghĩa là không gửi temperature cho provider.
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

    unsupported = [provider for provider in providers if provider not in {"openai", "deepseek", "gemini"}]
    if unsupported:
        raise RuntimeError(
            f"Unsupported provider(s) in {env_name}: {unsupported}. Expected openai, deepseek or gemini."
        )

    return providers  # type: ignore[return-value]
