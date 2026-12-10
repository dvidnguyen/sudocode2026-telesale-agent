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

export type TurnFeedback = {
  vote: "up" | "down"
  reason?: string | null
  note?: string | null
  proposed_case_id?: string | null
  voter?: string | null
  updated_at?: string | null
}

export type TurnRow = {
  turn: number
  customer_text: string
  customer_text_norm?: string | null
  agent_text: string
  lesson_versions?: { id: string; version: number }[]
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
  tokens?: { input: number; output: number } | null
  cost_usd?: number | null
  call_cost_usd?: number | null
  customer?: CustomerPublic | null
  brief?: CallBrief
  feedback?: TurnFeedback | null
  copilot?: { suggested: string; edited: boolean; author: string | null; acknowledged: string[]; kind?: string; assists?: ("fix" | "tone")[]; actions?: { tool: string; approved: boolean; edited: string[] }[] }
}

// Reflection lessons (gateway/lesson_routes.py)
export type Lesson = {
  suggested_reply?: string | null
  quality_version?: number | null
  issue?: string
  customer_quote?: string
  id: string
  status: "proposed" | "approved" | "testing" | "rejected" | "active" | "retired" | "rolled_back"
  objection: string
  lesson: string
  avoid: string | null
  quote: string
  turn: number
  call: string
  reasons: string[]
  reviewer?: string
  version: number
  revision: number
  group: string
  active_snapshot?: { version: number }
  evidence: { call: string; turn: number; quote: string; available?: boolean }[]
  uses: { call: string; turn: number; at: string; version: number }[]
  trials: LessonTrial[]
  trial_error?: string
  versions: { version: number; lesson: string; objection: string; status: string }[]
  history: { at: string; action: string; reviewer: string; version: number }[]
}

export type LessonRound = {
  round: number
  note: string
  decision: "keep" | "rollback"
  lessons: string[]
  rolled_back: string[]
  verdict: { harmful: boolean; reasons: string[] } | null
}

export type LessonTrial = { mode: string; id: string; version: number; model: string; provider: string; at: string;
  reviewer?: string; cases: { question: string; before: string; after: string; assessment: boolean | null; observable_ok: boolean; before_trace?: { tools: string[] }; after_trace?: { tools: string[]; lesson_versions: { id: string; version: number }[] }; chunk_ids: string[] }[] }
export type LessonsView = { lessons: Lesson[]; rounds: LessonRound[]; in_prompt: boolean;
  groups: Record<string, string>; calls: { id: string; turns: number; label: string }[] }
export type LessonDecision = { revision: number; status: "approved" | "active" | "rejected" | "retired" | "edit" | "assess";
  reviewer: string; lesson?: string; objection?: string; assessments?: boolean[]; reason?: string }

// Copilot mode (gateway/copilot_routes.py)
export type CallMode = "auto" | "copilot"

// `edit`: how the staff member may change the field on the card; null = read only.
export type CopilotField = { key: string; label: string; value: string; edit: "int" | "payment" | "address" | "datetime" | "text" | null; note?: string }
export type CopilotAction = { id: string; tool: string; label: string; fields: CopilotField[] }
export type CopilotEdits = Record<string, Record<string, string>> // action id → field key → new value

export type CopilotPending = {
  kind: "reply" | "action" | "empty"
  text: string
  actions: CopilotAction[]
  fallback: string | null
  customer_text: string
  guard: GuardEvent[]
  docs: string[]
  error?: string | null
}

export type CopilotFinding = {
  kind: string
  severity: "error" | "warn" | "info"
  message: string
  suggestion: string
  source: { chunk_id: string; title: string; file: string; excerpt: string } | null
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
  mode: CallMode
  updated_at: string
  last_text: string | null
  model: string | null
  cost_usd: number | null
  tokens: { input: number; output: number }
}

export type CallDetail = CallSummary & { brief: CallBrief; turns: TurnRow[]; result: EndCallResult | null }

export type C5CallSummary = {
  status: string
  reason: string | null
  candidates: number
  candidate_ids: string[]
}

export type EndCallResult = {
  written: boolean
  deleted: boolean
  outcome: string | null
  summary_ok: boolean
  writes: Record<string, unknown>[]
  events: { type: string; payload?: Record<string, unknown>; turn?: number | null; source?: string }[]
  cost_usd?: number | null
  c5?: C5CallSummary | null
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

// Models page (gateway/models_routes.py, docs/specs/models-page.md)
export type ModelKind = "chat" | "judge" | "embedding"

export type LlmModel = {
  id: string
  provider: string
  model: string
  kind: ModelKind
  tool_call: boolean
  price_in: number | null
  price_out: number | null
  enabled: boolean
  source: "seed" | "discovered" | "manual"
  note: string | null
  created_at: string
  updated_at: string
}

export type ModelsSummary = {
  total: number
  enabled: number
  providers_with_key: number
  providers_ok: number
  providers_failed: number
  cost_per_call_usd: number | null
  calls_priced: number
}

export type Ping = { ok: boolean; ms: number; at: string; error: string | null; discovered?: string[] }

export type ProviderStatus = {
  name: string
  label: string
  kind: ModelKind
  has_key: boolean
  base_url: string
  default_model: string
  last_ping: Ping | null
}

export type RoleRef = { provider: string; model: string }
export type JudgeMode = "off" | "shadow" | "on"

export type RuntimeDoc = {
  roles: { agent: RoleRef; decider: RoleRef; observer: RoleRef; extractor: RoleRef; judge: { model: string; verify: JudgeMode; approve: JudgeMode } }
  switches: { memory_enabled: boolean; rag: "sparse_colbert" | "none"; filler: boolean }
}

export type RuntimeView = {
  runtime: RuntimeDoc
  model_label: string
  applied_at: string | null
  source: "db" | "env"
  updated_at: string | null
  updated_by: string | null
}

// Tri thức (gateway/knowledge_routes.py, docs/specs/knowledge-page.md)
export type KbStatus = "hieu_luc" | "het_hieu_luc" | "noi_bo" | "an"

export type KbDoc = {
  chunk_id: string
  source_file: string
  source_note?: string
  title: string
  text: string
  status: KbStatus
  effective_from: string | null
  effective_to: string | null
  rewrite_text: string | null
  note: string | null
  source: "seed" | "manual" | null
  updated_at: string | null
  updated_by: string | null
}

export type KbDocsResponse = { docs: KbDoc[]; summary: { total: number; by_status: Record<KbStatus, number>; by_file: Record<string, number>; edited: number } }

export type KbCandidate = { chunk_id: string; title: string; source_file: string; score: number; kept: boolean; reason: string | null; meta_status: KbStatus; text: string }
export type KbSearch = { query: string; kept: string[]; candidates: KbCandidate[]; ms: number | null; old_wanted: boolean }

export type Playbook = { meta: Record<string, string>; intro: string; sections: { heading: string; text: string }[]; path: string }
export type ChangelogEntry = { chunk_id: string; effective: string; title: string; pairs: { field: string; old: string; new: string }[] }

export type Product = { sku: string; name: string; brand?: string; category?: string; list_price_vnd: number; stock?: number; attributes?: Record<string, unknown>; variants?: { variant_sku: string; [k: string]: unknown }[] }
export type Promotion = { promo_code: string; name: string; applies_to: string[]; type: string; gift_sku?: string | null; discount_vnd?: number; start: string; end: string; stackable?: boolean }
export type Catalog = { products: Product[]; promotions: Promotion[]; inventory: { reference_date: string; rule: string; events: Record<string, unknown>[] } }

// C.5 Knowledge Gap Loop & Feedback (gateway/c5_routes.py)
export type C5PrimaryCategory = "knowledge_gap" | "retrieval" | "tool" | "unclear"
export type C5Category = C5PrimaryCategory | "handoff"

export type C5FeedbackSummary = {
  up: number
  down: number
  total: number
  down_by_reason: Record<string, number>
}

export type C5Summary = {
  calls: { total: number; by_status: Record<string, number> }
  gaps: { pending: number; reviewed: number; published: number; by_category: Record<C5Category, number> }
  regressions: { total: number; passed: number }
  feedback: C5FeedbackSummary
}

export type C5Occurrence = {
  source_id: string
  source_type: string
  turn: number | null
  question_status: string
  answer_turn: number | null
  evidence: string | null
}

export type C5TopicDefinition = { id: string; label: string }

type C5RuleBasis = { id: string; title: string; basis_type: "btc" | "btc_inferred" | "team"; basis: string }
export type C5RuleCase = C5RuleBasis & {
  action: "raise" | "skip"
  example: string
  guidance: string
}
export type C5RuleTopic = C5TopicDefinition & { guidance: string; raise_guidance?: string; skip_guidance?: string; example?: string }
export type C5Rules = {
  version: number
  updated: string
  enabled: boolean
  can_edit: boolean
  goal: string
  conditions: C5RuleBasis[]
  cases: C5RuleCase[]
  topics: C5RuleTopic[]
  topic_guidance: string[]
  safety: string[]
  code_rules: { id: string; title: string; when: string }[]
}
export type C5RulesDraft = {
  base_version: number
  cases: Pick<C5RuleCase, "id" | "title" | "example" | "guidance">[]
  topics: C5RuleTopic[]
  topic_guidance?: string[]
}
export type C5RulesTrial = {
  raise: boolean
  reason: string
  rules_version: number
  rule_id: string | null
  rule_title: string | null
  topic: string | null
  missing: string | null
  source_ref: string | null
}

export type C5Candidate = {
  id: string
  topic?: string | null
  question: string | null
  question_status: string
  question_missing_reason: string | null
  category: C5Category | null
  rationale: string | null
  reviewer: string | null
  answer: string | null
  source: string | null
  approved: boolean
  published: boolean
  reviewable: boolean
  origin: string
  scenario: string | null
  call_name: string | null
  session: string | null
  run_id: string | null
  call_status: string | null
  started_at: string | null
  occurrences: C5Occurrence[]
  call_outcome?: string | null
  queue_exclusion?: { code: string; reason: string } | null
  ai_rule?: string | null
  ai_tags?: string[]
  needs_official_fact?: boolean
  why?: {
    kind: string | null
    missing: string | null
    reason: string
    checked: string | null
    rule_title: string | null
    next_step?: string
    source_ref?: string | null
    /** Why the agent missed an answer the shop data has: search missed it, agent skipped it, ... */
    miss_cause?: "rag_missed" | "agent_ignored" | "not_searched" | "tool_data" | null
    miss_label?: string | null
  } | null
  group?: {
    priority: "P0" | "P1" | "P2"
    reasons: string[]
    staff_reported: boolean
    ask_count: number
    recurrence_of: { case_id: string; question: string } | null
    members: { id: string; question: string; started_at: string | null }[]
  } | null
}

export type C5ContextToolCall = {
  name: string
  args: Record<string, unknown>
  status: "ok" | "empty" | "error"
  summary: string
}

export type C5ContextDoc = {
  chunk_id: string
  title?: string | null
  snippet?: string | null
  score?: number | null
}

export type C5ContextTurn = {
  turn: number
  customer_text: string
  agent_text: string
  intent: string | null
  route: string | null
  fallback: string | null
  pre_tool_sentence: string | null
  tool_calls: C5ContextToolCall[]
  retrieved_docs: C5ContextDoc[]
  guard: GuardEvent[]
  feedback: TurnFeedback | null
}

export type C5CandidateContext = {
  case_id: string
  available: boolean
  reason: string | null
  source_kind: "ui" | "eval" | "restricted" | "manual" | null
  run_dir: string | null
  session_id: string | null
  outcome: string | null
  brief: {
    products?: unknown[]
    products_advised?: unknown[]
    blockers?: unknown[]
    open_blockers?: unknown[]
    open_questions?: unknown[]
    facts?: unknown[]
    stale_warnings?: unknown[]
  } | null
  highlight_turns: number[]
  turns: C5ContextTurn[]
}

export type C5PublishResult = {
  case_id: string
  chunk_id: string
  doc_path: string
  case_path: string
  chunks: number | null
  indexed: boolean
  points: number | null
}

export type C5RegressionObservation = {
  schema_version: number
  observation_id: string
  case_id: string
  question: string
  expected_chunk_id: string
  model: string
  call_date?: string
  answer: string
  retrieved_chunk_ids: string[]
  checks: { answer_nonempty: boolean; no_fallback: boolean; approved_chunk_retrieved: boolean }
  status: "pending_human_review" | "observable_failure"
  observation_sha256: string
  path?: string
}

export type C5RegressionReview = {
  schema_version: number
  observation_sha256: string
  case_id: string
  reviewer: string
  rationale: string
  verdict: "pass" | "fail"
  path?: string
}

export type C5RegressionCase = {
  case_id: string
  expected_chunk_id: string
  question: string
  doc_exists: boolean
  source: string | null
  answer: string | null
  reviewer: string | null
  observation: C5RegressionObservation | null
  review: C5RegressionReview | null
}

export type C5RegressionCheckResult = {
  passed: boolean
  cases: { case_id: string; expected_chunk_id: string; passed: boolean; rank: number | null; retrieved_chunk_ids: string[] }[]
}

export type C5KnowledgeCheck = {
  status: "pass" | "wrong_answer" | "not_found" | "fallback" | "unchecked"
  answer: string
  reason: string
  stale: boolean
  question?: string
  changed?: boolean | null
  comparison?: C5KnowledgeReplay | null
}

export type C5RecordedTurn = { turn: number; question: string; answer: string }
export type C5KnowledgeReplay = {
  before: C5RecordedTurn
  history: C5RecordedTurn[]
  session_id: string | null
  source_kind: string
  fingerprint: string
}
export type C5KnowledgeComparison = {
  replay: C5KnowledgeReplay | null
  options: { turn: number; question: string }[]
  reason: string | null
}

export type C5KnowledgeEntry = {
  case_id: string
  question: string
  answer: string
  source: string
  index_state?: C5KnowledgeIndexState
  test: C5KnowledgeCheck | null
}

export type C5KnowledgeIndexState = "indexed" | "missing" | "outdated" | "unknown"

export type C5RoundMetrics = {
  tsr?: number | null
  tsr_passed?: number | null
  tsr_total?: number | null
  tsr_hard?: number | null
  rqr?: number | null
  rqr_redundant?: number | null
  rqr_total?: number | null
  ccr?: number | null
  hr_price_promo?: number | null
  hr_price_promo_wrong?: number | null
  hr_price_promo_total?: number | null
  hr_all?: number | null
  guardrail?: number | null
  avg_turns?: number | null
  calls_to_close?: number | null
  ttft_p50_ms?: number | null
  ttft_p95_ms?: number | null
  total_p50_ms?: number | null
  total_p95_ms?: number | null
  brief_p95_ms?: number | null
  n_turns?: number | null
}

export type C5RoundItem = {
  id: string
  n_scenarios: number | null
  system: C5RoundMetrics
  baseline: C5RoundMetrics | null
  feedback: {
    comparison_eligible: boolean | null
    scored_scenarios: number | null
    trace_scenarios: number | null
    restricted_scenarios_excluded: number | null
    outcomes_available: number | null
    outcomes_missing: number | null
  } | null
}

export type C5RoundComparison = {
  before: string
  after: string
  runs_per_round: number
  harmful: boolean
  reasons: string[]
  /** after − before, in points, by gate metric (tsr, rqr, ccr, hr_price, guardrail, over_escalation) */
  deltas: Record<string, number>
  /** how far a metric may move the wrong way before it counts as worse (reflection.gate) */
  limits: Record<string, number>
  hr_price_max: number
  /** measured before the knowledge base last changed: says nothing about the current one */
  stale?: boolean
  stale_reason?: string | null
}

export type C5StaffTurn = { customer: string; agent: string; chunks: string[] }

export type C5StaffCase = {
  case_id: string
  title: string
  decision: "add_doc" | "dismiss" | "specialist" | "wait_source" | null
  action: string | null
  vote: "up" | "down" | null
  expected_queue_after: boolean
  queue_before: boolean
  queue_after: boolean
  gate: string | null
  gate_expected: string[] | null
  gate_matches: boolean | null
  published: boolean
  expected_effect: string
  answer_before: string
  answer_after: string
  changed: boolean
  turns_before: C5StaffTurn[]
  turns_after: C5StaffTurn[]
}

/** The newest KG20 run: a simulated staff member votes, reviews and adds documents, then the calls run again. */
export type C5StaffRun = {
  run: string
  kind: "illustration"
  runs_per_stage: number
  summary?: {
    /** turns of questions that got a document where the agent said it had no information */
    added_no_info: { before: number; after: number; total: number }
    /** questions left waiting for a source where the agent still says it has no information */
    waiting_abstains: { before: number; after: number; total: number }
  }
  queue_matches: { before: number; after: number; total: number }
  false_positive: string[]
  missed: string[]
  gates: { matched: number; total: number }
  drift: boolean
  cases: C5StaffCase[]
}

export type C5Status = {
  feedback: { call_outcomes: number; thumbs: number; auto_eval_rounds: number }
  loop: { documents: number; regression_cases: number }
  review: { login_required: boolean; decisions: number; by_ai: number }
  gap_measurement: null | Record<string, unknown>
  staff_run?: C5StaffRun | null
}

export type C5RoundsResponse = {
  rounds: C5RoundItem[]
  ui_feedback: C5FeedbackSummary
  comparison?: C5RoundComparison | null
  status?: C5Status
}

export type QaTicketStatus = "open" | "triaged" | "approved" | "rejected" | "applied" | "verified"

export type QaTicketCategory =
  | "knowledge_gap"
  | "retrieval"
  | "tool"
  | "prompt"
  | "guard_false_positive"
  | "guard_ok"
  | "label_error"
  | "handoff"
  | "unclear"

export type QaFixLayer = "tool_desc" | "prompt" | "code_guard" | "rag_doc" | "retrieval" | "none"

export type QaTriggerSource =
  | "guard_fallback"
  | "guard_regenerate"
  | "guard_flag"
  | "jev_flag"
  | "tool_error"
  | "tool_empty"
  | "turn_error"
  | "ui_feedback"
  | "manual"

export type QaTicketSummary = {
  total: number
  open: number
  triaged: number
  approved: number
  rejected: number
  applied: number
  verified: number
  heard_wrong: number
  blocked_draft: number
}

export type QaTicket = {
  id: string
  trigger_source: QaTriggerSource
  severity: "high" | "medium"
  status: QaTicketStatus
  source_kind: string
  run_id: string | null
  run_dir: string | null
  scenario: string | null
  call_name: string | null
  session_id: string | null
  turn: number | null
  trace_ref: string | null
  git_revision: string | null
  playbook_version: string | null
  catalog_version: string | null
  customer_text: string
  draft_agent_text: string | null
  final_agent_text: string
  tool_calls: C5ContextToolCall[]
  retrieved_docs: C5ContextDoc[]
  guard_notes: { kinds?: string[]; action?: string; removed?: string; source?: string; tool?: string; findings?: string[] }[]
  customer_heard_wrong: boolean
  impact_summary: string
  repeat_count: number
  suggested_category: QaTicketCategory
  diagnosis_note: string
  proposed_fix_layer: QaFixLayer
  proposed_fix_note: string | null
  confirmed_category: QaTicketCategory | null
  fix_layer: QaFixLayer | null
  target_files: string[]
  risk_note: string | null
  regression_test_ref: string | null
  decision_rationale: string | null
  reviewer: string | null
  reviewed_at: string | null
  verification_note: string | null
  verified_golden_set: string | null
  rollback_ref: string | null
  linked_gap_id: string | null
  created_at: string | null
  updated_at: string | null
}

export type QaTicketContext = {
  ticket_id: string
  available: boolean
  reason: string | null
  outcome: string | null
  brief: C5CandidateContext["brief"]
  highlight_turns: number[]
  turns: C5ContextTurn[]
}
