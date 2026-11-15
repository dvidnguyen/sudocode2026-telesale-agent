// Shapes the gateway returns (gateway/call_routes.py). Field names follow BTC schemas where one exists
// (call_brief.schema.json, trace_log.schema.json); nothing is computed on the UI side.

export type Identity = { phone?: string; zalo_id?: string; fb_id?: string }

export type CustomerPublic = {
  status: "known" | "ambiguous" | "unknown"
  customer_id?: string
  name?: string
  honorific?: string
}

export type LastSession = { session_id?: string; date?: string; channel?: string; summary?: string; outcome?: string }

export type ProductAdvised = {
  sku: string
  name?: string
  price_quoted_vnd?: number
  promo_code?: string | null
  promo_still_active?: boolean | null
  quoted_on?: string
}

// BTC schemas/call_brief.schema.json (+ optional fields the harness adds). `{}` when the caller is new.
export type CallBrief = {
  customer_phone?: string
  customer_name?: string | null
  honorific?: string | null
  is_returning?: boolean
  n_previous_sessions?: number
  last_session?: LastSession | null
  profile_facts?: Record<string, unknown>
  products_advised?: ProductAdvised[]
  orders?: { order_id?: string; variant_sku?: string; status?: string }[]
  open_blockers?: string[]
  open_questions?: string[]
  must_not_ask?: string[]
  stale_warnings?: string[]
  suggested_opening?: string
  suggested_next_action?: string
  generated_at?: string
  latency_ms?: number
  precomputed_parts?: string[]
}

export type ToolCall = { name: string; args: Record<string, unknown>; result: Record<string, unknown> }

export type GuardEvent = { kinds: string[]; removed: string; action: "regenerate" | "fallback" | "flag"; risk?: number | null }

export type JudgeDecision = { findings?: string[]; unsettled?: string[]; risk?: number | null; action?: string; approved?: boolean; below?: string[] }

export type JudgeResult = {
  tool?: string
  version?: string
  model?: string
  ms?: number
  error?: string
  answers?: Record<string, unknown>
  decision?: JudgeDecision
}

export type TurnRow = {
  turn: number
  customer_text: string
  customer_text_norm?: string | null
  agent_text: string
  tool_calls: ToolCall[]
  ttft_ms: number | null
  ttft_content_ms: number | null
  pre_tool_sentence?: boolean | "harness" | null
  total_ms: number
  route?: string | null
  retrieval?: { query?: string; chunk_ids?: string[]; ms?: number | null; version_note?: string } | null
  guard: GuardEvent[]
  judge_tool: JudgeResult[]
  fallback?: string | null
  at: string
  customer?: CustomerPublic | null
  brief?: CallBrief
}

export type TraceRow = TurnRow & {
  intent?: string | null
  questions?: unknown
  claims?: unknown
  facts?: Record<string, unknown> | null
  facts_used?: string[] | null
  judge?: JudgeResult | null
  note_source?: string | null
}

export type CallSummary = {
  session_id: string
  identity: Identity
  on: string
  channel: string
  started_at: string
  customer: CustomerPublic | null
  ended: boolean
  n_turns: number
  outcome: string | null
  has_brief: boolean
  assignee: string | null
  updated_at: string
  last_text: string | null
}

export type CallDetail = CallSummary & { brief: CallBrief; turns: TurnRow[]; result: EndCallResult | null }

export type EndCallResult = {
  written: boolean
  deleted: boolean
  outcome: string | null
  summary_ok: boolean
  writes: Record<string, unknown>[]
  events: { type: string; payload?: Record<string, unknown>; turn?: number | null; source?: string }[]
}

export type Episode = { session_id: string; customer_id: string; channel: string; call_date: string; summary: string | null; outcome: string | null }

export type EpisodeEvent = {
  id: string
  session_id: string
  call_date: string
  turn: number | null
  type: string
  payload: Record<string, unknown>
  source: string
}

export type Timeline = { episodes: Episode[]; events: EpisodeEvent[] }

export type StreamEvent = { chunk: string } | { done: true; turn: TurnRow } | { error: string }
