// Browser client for the gateway, through the same-origin rewrite /api/gw/* (cookies travel along).
// A 401 `token_expired` is refreshed once through the BFF (/api/auth/refresh) and the call retried.
import type {
  CallBrief,
  CallDetail,
  CallSummary,
  Catalog,
  ChangelogEntry,
  CustomerPublic,
  KbDoc,
  KbDocsResponse,
  KbSearch,
  Playbook,
  EndCallResult,
  Identity,
  LlmModel,
  ModelsSummary,
  ProviderStatus,
  RuntimeDoc,
  RuntimeView,
  StreamEvent,
  Timeline,
  TraceRow,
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

async function request(path: string, init: RequestInit = {}, retried = false): Promise<Response> {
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
