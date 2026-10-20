from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from telesale_agent.config.env import int_env, list_env, number_env, optional_env

ProviderName = Literal["openai", "gemini"]
LLMRole = Literal["customer", "agent"]


@dataclass(frozen=True)
class ProviderConfig:
    provider: ProviderName
    api_key_env: str
    model: str
    temperature: float
    max_output_tokens: int


def get_provider_config(provider: ProviderName) -> ProviderConfig:
    configs: dict[ProviderName, ProviderConfig] = {
        "openai": ProviderConfig(
            provider="openai",
            api_key_env="OPENAI_API_KEY",
            model=optional_env("OPENAI_MODEL", "gpt-5"),
            temperature=number_env("OPENAI_TEMPERATURE", 0.35),
            max_output_tokens=int_env("OPENAI_MAX_OUTPUT_TOKENS", 700),
        ),
        "gemini": ProviderConfig(
            provider="gemini",
            api_key_env="GEMINI_API_KEY",
            model=optional_env("GEMINI_MODEL", "gemini-3.8-flash"),
            temperature=number_env("GEMINI_TEMPERATURE", 0.35),
            max_output_tokens=int_env("GEMINI_MAX_OUTPUT_TOKENS", 700),
        ),
    }
    return configs[provider]


def get_role_provider_sequence(role: LLMRole) -> list[ProviderName]:
    env_name = (
        "SIM_CUSTOMER_PROVIDER_SEQUENCE"
        if role == "customer"
        else "SIM_AGENT_PROVIDER_SEQUENCE"
    )
    fallback: list[str] = ["openai", "gemini"] if role == "customer" else ["gemini", "openai"]
    providers = list_env(env_name, fallback)

    unsupported = [provider for provider in providers if provider not in {"openai", "gemini"}]
    if unsupported:
        raise RuntimeError(
            f"Unsupported provider(s) in {env_name}: {unsupported}. Expected openai or gemini."
        )

    return providers  # type: ignore[return-value]
