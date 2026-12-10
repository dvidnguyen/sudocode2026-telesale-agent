// Browser client for the gateway, through the same-origin rewrite /api/gw/* (cookies travel along).
// A 401 `token_expired` is refreshed once through the BFF (/api/auth/refresh) and the call retried.
import type {
  C5Candidate,
  C5CandidateContext,
  C5Category,
  C5KnowledgeCheck,
  C5KnowledgeComparison,
  C5KnowledgeEntry,
  C5PublishResult,
  C5RegressionCase,
  C5RegressionCheckResult,
  C5RegressionObservation,
  C5RegressionReview,
  C5RoundsResponse,
  C5Rules,
  C5RulesDraft,
  C5RulesTrial,
  C5Summary,
  CallBrief,
  CallDetail,
  CallMode,
  CallSummary,
  Catalog,
  ChangelogEntry,
  CopilotFinding,
  CopilotPending,
  CustomerPublic,
  EndCallResult,
  Identity,
  KbDoc,
  KbDocsResponse,
  KbSearch,
  Lesson,
  LessonDecision,
  LessonsView,
  LlmModel,
  ModelsSummary,
  Playbook,
  ProviderStatus,
  QaTicket,
  QaTicketContext,
  QaTicketSummary,
  RuntimeDoc,
  RuntimeView,
  StreamEvent,
  Timeline,
  TraceRow,
  TurnFeedback,
  TurnRow,
} from "@/lib/types"

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message)
  }
}

async function readError(res: Response): Promise<ApiError> {
  const body = (await res.json().catch(() => null)) as { detail?: { code?: string; message?: string } | string } | null
  const detail = body && typeof body === "object" ? body.detail : undefined
  if (detail && typeof detail === "object") return new ApiError(res.status, detail.code ?? "error", detail.message ?? res.statusText)
  return new ApiError(res.status, "error", typeof detail === "string" ? detail : res.statusText)
}

export async function request(path: string, init: RequestInit = {}, retried = false): Promise<Response> {
  const res = await fetch(`/api/gw${path}`, { ...init, headers: { "content-type": "application/json", ...(init.headers ?? {}) } })
  if (res.ok) return res
  const err = await readError(res)
  if (err.status === 401 && err.code === "token_expired" && !retried) {
    const r = await fetch("/api/auth/refresh", { method: "POST" })
    if (r.ok) return request(path, init, true)
  }
  throw err
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  return (await request(path, init)).json() as Promise<T>
}

export function listCalls() {
  return json<{ calls: CallSummary[] }>("/calls").then((r) => r.calls)
}

export function getCall(sessionId: string) {
  return json<CallDetail>(`/calls/${encodeURIComponent(sessionId)}`)
}

export function startCall(identity: Identity, on?: string) {
  return json<{ session_id: string; brief: CallBrief; customer: CustomerPublic | null }>("/calls", {
    method: "POST",
    body: JSON.stringify({ identity, on: on || undefined }),
  })
}

export function patchCall(sessionId: string, body: { assignee: string | null }) {
  return json<CallSummary>(`/calls/${encodeURIComponent(sessionId)}`, { method: "PATCH", body: JSON.stringify(body) })
}

export function endCall(sessionId: string) {
  return json<EndCallResult>(`/calls/${encodeURIComponent(sessionId)}/end`, { method: "POST" })
}

// Reflection lessons
export function listLessons() {
  return json<LessonsView>("/lessons", { cache: "no-store" })
}

export function decideLesson(id: string, body: LessonDecision) {
  return json<Lesson>(`/lessons/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(body) })
}

// Copilot mode
function copilotPath(sessionId: string, step = "") {
  return `/calls/${encodeURIComponent(sessionId)}/copilot${step}`
}

export function setCallMode(sessionId: string, mode: CallMode) {
  return json<{ mode: CallMode }>(`/calls/${encodeURIComponent(sessionId)}/mode`, { method: "PUT", body: JSON.stringify({ mode }) })
}

export function getCopilot(sessionId: string) {
  return json<{ mode: CallMode; pending: CopilotPending | null }>(copilotPath(sessionId))
}

export function copilotStep(sessionId: string, step: "suggest" | "rewrite" | "decide", body: Record<string, unknown>) {
  return json<{ pending: CopilotPending }>(copilotPath(sessionId, `/${step}`), { method: "POST", body: JSON.stringify(body) }).then((r) => r.pending)
}

export function checkReply(sessionId: string, text: string) {
  return json<{ findings: CopilotFinding[] }>(copilotPath(sessionId, "/check"), { method: "POST", body: JSON.stringify({ text }) })
}

// Edits the sentence being typed: no hint = fix what the check found, else only change its tone. Stores nothing.
export function reviseReply(sessionId: string, text: string, hint: string) {
  return json<{ text: string; findings: CopilotFinding[] }>(copilotPath(sessionId, "/revise"), { method: "POST", body: JSON.stringify({ text, hint }) })
}

export function sendReply(sessionId: string, text: string, acknowledged: boolean) {
  return json<{ turn: TurnRow }>(copilotPath(sessionId, "/send"), { method: "POST", body: JSON.stringify({ text, acknowledged }) }).then((r) => r.turn)
}

export function getTrace(sessionId: string) {
  return json<CallSummary & { turns: TraceRow[] }>(`/calls/${encodeURIComponent(sessionId)}/trace`)
}

export function getTimeline(customerId: string) {
  return json<Timeline>(`/customers/${encodeURIComponent(customerId)}/timeline`)
}

// One customer turn as SSE: yields every `data:` event (chunk → done | error) as it arrives.
export async function* streamTurn(sessionId: string, text: string, signal?: AbortSignal): AsyncGenerator<StreamEvent> {
  const res = await request(`/calls/${encodeURIComponent(sessionId)}/turns`, { method: "POST", body: JSON.stringify({ text }), signal })
  if (!res.body) throw new ApiError(502, "no_body", "gateway không trả stream")
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let at: number
    while ((at = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, at)
      buffer = buffer.slice(at + 2)
      for (const line of frame.split("\n")) {
        if (line.startsWith("data: ")) yield JSON.parse(line.slice(6)) as StreamEvent
      }
    }
  }
}

// Models page
export function listModels() {
  return json<{ models: LlmModel[]; summary: ModelsSummary }>("/models")
}

export function addModel(body: { provider: string; model: string; kind: string; tool_call: boolean; source?: "manual" | "discovered" }) {
  return json<LlmModel>("/models", { method: "POST", body: JSON.stringify(body) })
}

export function patchModel(id: string, body: Partial<Pick<LlmModel, "price_in" | "price_out" | "tool_call" | "enabled" | "note">>) {
  return json<LlmModel>(`/models/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(body) })
}

export function listProviders() {
  return json<{ providers: ProviderStatus[] }>("/providers").then((r) => r.providers)
}

export function pingProvider(name: string) {
  return json<ProviderStatus>(`/providers/${encodeURIComponent(name)}/ping`, { method: "POST" })
}

export function getRuntime() {
  return json<RuntimeView>("/runtime")
}

export function putRuntime(doc: RuntimeDoc) {
  return json<RuntimeView>("/runtime", { method: "PUT", body: JSON.stringify(doc) })
}

// Tri thức
export function listKbDocs() {
  return json<KbDocsResponse>("/knowledge/docs")
}

export function patchKbDoc(chunkId: string, body: { status?: string; effective_from?: string | null; effective_to?: string | null; rewrite_text?: string | null; note?: string | null; clear?: string[] }) {
  return json<KbDoc>(`/knowledge/docs/${encodeURIComponent(chunkId)}`, { method: "PATCH", body: JSON.stringify(body) })
}

export function searchKb(q: string) {
  return json<KbSearch>(`/knowledge/search?q=${encodeURIComponent(q)}`)
}

export function getPlaybook() {
  return json<Playbook>("/knowledge/playbook")
}

export function getChangelog() {
  return json<{ entries: ChangelogEntry[] }>("/knowledge/changelog").then((r) => r.entries)
}

export function getCatalog() {
  return json<Catalog>("/knowledge/catalog")
}

// Turn feedback & C.5 Knowledge Gap Loop
export function submitTurnFeedback(
  sessionId: string,
  turn: number,
  body: { vote: "up" | "down"; reason?: string; note?: string; create_gap?: boolean; question?: string; topic?: string | null },
) {
  return json<TurnFeedback & { session_id: string; turn: number }>(
    `/calls/${encodeURIComponent(sessionId)}/turns/${turn}/feedback`,
    { method: "POST", body: JSON.stringify(body) },
  )
}

export function getC5Summary(scope: "actionable" | "all" = "actionable") {
  return json<C5Summary>(`/c5/summary?scope=${encodeURIComponent(scope)}`)
}

export function listC5Topics() {
  return getC5Rules().then((result) => result.topics ?? [])
}

export function getC5Rules() {
  return json<C5Rules>("/c5/rules", { cache: "no-store" })
}

export function saveC5Rules(draft: C5RulesDraft) {
  return json<C5Rules>("/c5/rules", { method: "PUT", body: JSON.stringify(draft) })
}

export function trialC5Rules(body: { question: string; answer: string; draft?: C5RulesDraft }) {
  return json<C5RulesTrial>("/c5/rules/trial", { method: "POST", body: JSON.stringify(body) })
}

export function listC5Candidates(
  params: { status?: string; category?: string; q?: string; limit?: number; scope?: "actionable" | "all" } = {},
) {
  const sp = new URLSearchParams()
  if (params.status && params.status !== "all") sp.set("status", params.status)
  if (params.category && params.category !== "all") sp.set("category", params.category)
  if (params.q?.trim()) sp.set("q", params.q.trim())
  if (params.limit) sp.set("limit", String(params.limit))
  if (params.scope) sp.set("scope", params.scope)
  const qs = sp.toString()
  return json<{ candidates: C5Candidate[]; total: number }>(`/c5/candidates${qs ? `?${qs}` : ""}`)
}

export function getC5CandidateContext(caseId: string) {
  return json<C5CandidateContext>(`/c5/candidates/${encodeURIComponent(caseId)}/context`)
}

export function proposeC5Gap(body: { session_id: string; turn?: number; question: string; topic?: string | null }) {
  return json<{ case_id: string; created: boolean; question: string; approved: boolean }>("/c5/propose", {
    method: "POST",
    body: JSON.stringify(body),
  })
}

export function reviewC5Candidate(
  caseId: string,
  body: { category: C5Category; rationale: string; answer?: string; source?: string; official_fact?: boolean; conflicts_ack?: boolean },
) {
  return json<{ id: string; category: C5Category; reviewer: string; approved: boolean }>(
    `/c5/candidates/${encodeURIComponent(caseId)}/review`,
    { method: "POST", body: JSON.stringify(body) },
  )
}

export function publishC5Candidate(caseId: string) {
  return json<C5PublishResult>(`/c5/candidates/${encodeURIComponent(caseId)}/publish`, { method: "POST" })
}

export function listC5Regressions() {
  return json<{ cases: C5RegressionCase[] }>("/c5/regressions").then((r) => r.cases)
}

export async function listC5KnowledgeChecks() {
  try {
    return (await json<{ items: C5KnowledgeEntry[] }>("/c5/knowledge", { cache: "no-store" })).items
  } catch (error) {
    // Older gateways expose only the regression cases.
    if (error instanceof ApiError && error.status === 404) return []
    throw error
  }
}

export function getC5KnowledgeComparison(caseId: string, turn?: number) {
  return json<C5KnowledgeComparison>(`/c5/knowledge/${encodeURIComponent(caseId)}/comparison${turn ? `?turn=${turn}` : ""}`, { cache: "no-store" })
}

export function testC5Knowledge(caseId: string, turn?: number) {
  return json<C5KnowledgeCheck>(`/c5/knowledge/${encodeURIComponent(caseId)}/test`, {
    method: "POST", body: JSON.stringify(turn ? { turn } : {}),
  })
}

export function checkC5Regressions() {
  return json<C5RegressionCheckResult>("/c5/regressions/check", { method: "POST" })
}

export function runC5Regression(caseId: string) {
  return json<C5RegressionObservation>(`/c5/regressions/${encodeURIComponent(caseId)}/run`, { method: "POST" })
}

export function reviewC5Regression(
  caseId: string,
  body: { observation_id: string; verdict: "pass" | "fail"; rationale: string },
) {
  return json<C5RegressionReview>(`/c5/regressions/${encodeURIComponent(caseId)}/review`, {
    method: "POST",
    body: JSON.stringify(body),
  })
}

export function listC5Rounds() {
  return json<C5RoundsResponse>("/c5/rounds")
}

export function listQaTickets(
  params: { status?: string; category?: string; trigger_source?: string; impact?: string; q?: string } = {},
) {
  const sp = new URLSearchParams()
  if (params.status && params.status !== "all") sp.set("status", params.status)
  if (params.category && params.category !== "all") sp.set("category", params.category)
  if (params.trigger_source && params.trigger_source !== "all") sp.set("trigger_source", params.trigger_source)
  if (params.impact && params.impact !== "all") sp.set("impact", params.impact)
  if (params.q?.trim()) sp.set("q", params.q.trim())
  const qs = sp.toString()
  return json<{ tickets: QaTicket[]; total: number; summary: QaTicketSummary }>(`/qa/tickets${qs ? `?${qs}` : ""}`)
}

export function syncQaTickets() {
  return json<{ synced: number; runs_scanned: string[] }>("/qa/tickets/sync", { method: "POST" })
}

export function getQaTicketContext(ticketId: string) {
  return json<QaTicketContext>(`/qa/tickets/${encodeURIComponent(ticketId)}/context`)
}

export function decideQaTicket(
  ticketId: string,
  body: {
    decision: "approve" | "request_revision" | "reject" | "mark_applied" | "mark_verified"
    rationale: string
    confirmed_category?: string
    fix_layer?: string
    target_files?: string[]
    risk_note?: string
    regression_test_ref?: string
    trace_ref?: string
    verification_note?: string
    verified_golden_set?: string
    rollback_ref?: string
    push_to_m1?: boolean
  },
) {
  return json<QaTicket>(`/qa/tickets/${encodeURIComponent(ticketId)}/decision`, {
    method: "POST",
    body: JSON.stringify(body),
  })
}

// GET / DELETE helpers for feature modules that keep their own types (lib/dashboard.ts, lib/customers.ts).
export function gwGet<T>(path: string) {
  return json<T>(path)
}

export function gwSend<T>(path: string, method: string, body?: unknown) {
  return json<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
}

export function gwDelete<T>(path: string) {
  return json<T>(path, { method: "DELETE" })
}

export function trialLesson(id: string, revision: number, draft?: { lesson: string; objection: string }) {
  return json<Lesson>(`/lessons/${encodeURIComponent(id)}/trial`, { method: "POST", body: JSON.stringify({ revision, ...draft }) })
}
export function generateLessons(session_id: string) {
  return json<{ count: number }>("/lessons/generate", { method: "POST", body: JSON.stringify({ session_id }) })
}
