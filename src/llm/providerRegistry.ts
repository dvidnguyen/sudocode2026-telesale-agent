import { getProviderConfig, getRoleProviderSequence } from "../config/llm.config.js";
import { GeminiProvider } from "./providers/gemini.provider.js";
import { OpenAIProvider } from "./providers/openai.provider.js";
import type { LLMClient, LLMProviderName, LLMRole } from "./types.js";

export function createLLMClient(provider: LLMProviderName): LLMClient {
  const config = getProviderConfig(provider);

  switch (provider) {
    case "openai":
      return new OpenAIProvider(config);
    case "gemini":
      return new GeminiProvider(config);
    default:
      return assertNever(provider);
  }
}

export function createRoleLLMClients(role: LLMRole): LLMClient[] {
  return getRoleProviderSequence(role).map((provider) => createLLMClient(provider));
}

function assertNever(value: never): never {
  throw new Error(`Unsupported provider: ${value}`);
}
