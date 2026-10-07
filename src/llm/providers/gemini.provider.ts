import { GoogleGenAI } from "@google/genai";
import { requiredEnv } from "../../config/env.js";
import type {
  GenerateTextRequest,
  GenerateTextResult,
  LLMClient,
  LLMMessage,
  ProviderConfig
} from "../types.js";

export class GeminiProvider implements LLMClient {
  readonly provider = "gemini" as const;
  readonly model: string;

  private readonly client: GoogleGenAI;
  private readonly config: ProviderConfig;

  constructor(config: ProviderConfig) {
    this.config = config;
    this.model = config.model;
    this.client = new GoogleGenAI({ apiKey: requiredEnv(config.apiKeyEnv) });
  }

  async generateText(request: GenerateTextRequest): Promise<GenerateTextResult> {
    const response = await this.client.models.generateContent({
      model: this.model,
      contents: toGeminiContents(request.messages),
      config: {
        systemInstruction: toGeminiSystemInstruction(request.messages),
        temperature: request.temperature ?? this.config.temperature,
        maxOutputTokens: request.maxOutputTokens ?? this.config.maxOutputTokens
      }
    });

    return {
      text: response.text ?? "",
      provider: this.provider,
      model: this.model,
      raw: response
    };
  }
}

function toGeminiSystemInstruction(messages: LLMMessage[]): string {
  return messages
    .filter((message) => message.role === "system" || message.role === "developer")
    .map((message) => `[${message.role}]\n${message.content}`)
    .join("\n\n");
}

function toGeminiContents(messages: LLMMessage[]) {
  const contents = messages
    .filter((message) => message.role === "user" || message.role === "assistant")
    .map((message) => ({
      role: message.role === "assistant" ? "model" : "user",
      parts: [{ text: message.content }]
    }));

  if (contents.length > 0) return contents;

  return [
    {
      role: "user",
      parts: [{ text: "Generate the next simulator turn from the system instruction." }]
    }
  ];
}
