export type LLMProviderName = "openai" | "gemini";

export type LLMRole = "customer" | "agent";

export type LLMMessageRole = "system" | "developer" | "user" | "assistant";

export interface LLMMessage {
  role: LLMMessageRole;
  content: string;
}

export interface ProviderConfig {
  provider: LLMProviderName;
  apiKeyEnv: string;
  model: string;
  temperature: number;
  maxOutputTokens: number;
}

export interface GenerateTextRequest {
  role: LLMRole;
  messages: LLMMessage[];
  temperature?: number;
  maxOutputTokens?: number;
  metadata?: Record<string, string>;
}

export interface GenerateTextResult {
  text: string;
  provider: LLMProviderName;
  model: string;
  raw?: unknown;
}

export interface LLMClient {
  readonly provider: LLMProviderName;
  readonly model: string;
  generateText(request: GenerateTextRequest): Promise<GenerateTextResult>;
}
