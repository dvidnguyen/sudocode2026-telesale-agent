import type { LLMClient, LLMRole } from "../llm/types.js";
import { buildMessagesForRole } from "./promptBuilder.js";
import type { ConversationTurn, SimulationContext, SimulatorActor } from "./types.js";

export class LLMSimulatorActor implements SimulatorActor {
  constructor(
    readonly role: LLMRole,
    private readonly llm: LLMClient
  ) {}

  async nextTurn(
    context: SimulationContext,
    previousTurns: ConversationTurn[]
  ): Promise<ConversationTurn> {
    const result = await this.llm.generateText({
      role: this.role,
      messages: buildMessagesForRole(this.role, context, previousTurns),
      metadata: {
        session_id: context.session.session_id,
        provider: this.llm.provider,
        model: this.llm.model
      }
    });

    return {
      turnId: nextTurnId(context.session.session_id, previousTurns.length + 1),
      speaker: this.role === "customer" ? "C" : "A",
      text: cleanupTurnText(result.text)
    };
  }
}

function nextTurnId(sessionId: string, turnNo: number): string {
  return `${sessionId}-T${String(turnNo).padStart(3, "0")}`;
}

function cleanupTurnText(text: string): string {
  return text
    .trim()
    .replace(/^(C|A|Khách|Nhân viên)\s*:\s*/i, "")
    .trim();
}
