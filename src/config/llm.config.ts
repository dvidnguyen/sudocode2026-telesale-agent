import { listEnv, numberEnv, optionalEnv } from "./env.js";
import type { LLMProviderName, LLMRole, ProviderConfig } from "../llm/types.js";

export const llmProviderConfigs: Record<LLMProviderName, ProviderConfig> = {
  openai: {
    provider: "openai",
    apiKeyEnv: "OPENAI_API_KEY",
    model: optionalEnv("OPENAI_MODEL", "gpt-5"),
    temperature: numberEnv("OPENAI_TEMPERATURE", 0.35),
    maxOutputTokens: numberEnv("OPENAI_MAX_OUTPUT_TOKENS", 700)
  },
  gemini: {
    provider: "gemini",
    apiKeyEnv: "GEMINI_API_KEY",
    model: optionalEnv("GEMINI_MODEL", "gemini-3.8-flash"),
    temperature: numberEnv("GEMINI_TEMPERATURE", 0.35),
    maxOutputTokens: numberEnv("GEMINI_MAX_OUTPUT_TOKENS", 700)
  }
};

export function getProviderConfig(provider: LLMProviderName): ProviderConfig {
  return llmProviderConfigs[provider];
}

export function getRoleProviderSequence(role: LLMRole): LLMProviderName[] {
  const envName =
    role === "customer"
      ? "SIM_CUSTOMER_PROVIDER_SEQUENCE"
      : "SIM_AGENT_PROVIDER_SEQUENCE";

  const fallback: LLMProviderName[] =
    role === "customer" ? ["openai", "gemini"] : ["gemini", "openai"];

  return listEnv(envName, fallback).map((provider) => {
    if (provider !== "openai" && provider !== "gemini") {
      throw new Error(
        `Unsupported provider "${provider}" in ${envName}. Expected openai or gemini.`
      );
    }
    return provider;
  });
}
