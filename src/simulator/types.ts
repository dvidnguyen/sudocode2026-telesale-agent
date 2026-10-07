import type { LLMRole } from "../llm/types.js";

export type Speaker = "C" | "A";

export interface ConversationTurn {
  turnId: string;
  speaker: Speaker;
  text: string;
  spokenText?: string;
}

export interface SessionPlan {
  customer_id: string;
  persona_id: string;
  journey_id: string;
  session_id: string;
  session_no: string;
  session_count: string;
  customer_name: string;
  honorific: string;
  region: string;
  channel: string;
  channel_identity: string;
  day_offset: string;
  journey_name: string;
  journey_type: string;
  from_state: string;
  to_state: string;
  business_capability: string;
  primary_need: string;
  target_sku: string;
  target_product_name: string;
  generation_facts_json: string;
  session_goal: string;
  session_role: string;
  session_outcome: string;
  beats: string;
  customer_state: string;
  audio_required: string;
  target_audio_sec: string;
}

export interface SimulationContext {
  session: SessionPlan;
  journeySessions: SessionPlan[];
  generationFacts: Record<string, unknown>;
  customer: Record<string, unknown> | undefined;
  persona: Record<string, unknown> | undefined;
  product: Record<string, unknown> | undefined;
  sourceFacts: {
    promotions: unknown;
    inventoryTimeline: unknown;
  };
}

export interface SimulatorActor {
  role: LLMRole;
  nextTurn(context: SimulationContext, previousTurns: ConversationTurn[]): Promise<ConversationTurn>;
}
