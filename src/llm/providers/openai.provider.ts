import OpenAI from "openai";
import { requiredEnv } from "../../config/env.js";
import type {
  GenerateTextRequest,
  GenerateTextResult,
  LLMClient,
  LLMMessage,
  ProviderConfig
} from "../types.js";

export class OpenAIProvider implements LLMClient {
  readonly provider = "openai" as const;
  readonly model: string;

  private readonly client: OpenAI;
  private readonly config: ProviderConfig;

  constructor(config: ProviderConfig) {
    this.config = config;
    this.model = config.model;
    this.client = new OpenAI({ apiKey: requiredEnv(config.apiKeyEnv) });
  }

  async generateText(request: GenerateTextRequest): Promise<GenerateTextResult> {
    const response = await this.client.responses.create({
      model: this.model,
      input: toOpenAIInput(request.messages),
      temperature: request.temperature ?? this.config.temperature,
      max_output_tokens: request.maxOutputTokens ?? this.config.maxOutputTokens
    });

    return {
      text: response.output_text ?? "",
      provider: this.provider,
      model: this.model,
      raw: response
    };
  }
}

function toOpenAIInput(messages: LLMMessage[]) {
  return messages.map((message) => ({
    role: message.role,
    content: [
      {
        type: "input_text",
        text: message.content
      }
    ]
  })) as OpenAI.Responses.ResponseInput;
}
