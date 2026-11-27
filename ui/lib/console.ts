// Test console client (gateway/console_routes.py, docs/specs/test-console.md): setup helpers, steps stream, memory view.
import { ApiError, gwGet, gwSend, request } from "@/lib/api"
import type { CallBrief, CustomerPublic, Identity, TurnRow } from "@/lib/types"

export type Channel = { id: string; label: string; kind: "phone" | "zalo_id" | "fb_id" }
export type CrmCustomer = {
  customer_id: string
  name: string | null
  honorific: string | null
  region: string | null
  phone: string | null
  zalo_id: string | null
  fb_id: string | null
  n_orders: number
}
export type AsrState = { current: string | null; model_id: string | null; device: string | null; loaded: boolean; error: string | null; options: { id: string; model_id: string }[] }
export type ConsoleOptions = { channels: Channel[]; crm: CrmCustomer[]; default_on: string; asr: AsrState | null }

export type Step = { node: string; ms: number; at_ms: number; [detail: string]: unknown }
export type MemFact = { key: string; value: unknown; observed_at?: string; stale?: boolean }
export type CustomerDetail = { customer_id: string; name: string | null; facts: MemFact[]; episodes: { session_id: string; summary: string | null; outcome: string | null }[] }

export type ConsoleEvent = { chunk: string } | { step: Step } | { done: true; turn: TurnRow } | { error: string }

export const getOptions = () => gwGet<ConsoleOptions>("/console/options")
export const freshIdentity = (kind: Channel["kind"]) => gwSend<{ kind: string; value: string }>("/console/fresh-identity", "POST", { kind })
export const resetMemory = (identity: Identity) =>
  gwSend<{ ok: boolean; customer_ids: string[]; facts: number; calls: number }>("/console/reset-memory", "POST", { identity })
export const setAsr = (model: string) => gwSend<AsrState>("/console/asr", "PUT", { model })
export const getCustomerDetail = (id: string, on?: string) =>
  gwGet<CustomerDetail>(`/customers/${encodeURIComponent(id)}${on ? `?on=${on}` : ""}`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) return null
    throw e
  })

export function startConsoleCall(identity: Identity, on: string, channel: string) {
  return gwSend<{ session_id: string; brief: CallBrief; customer: CustomerPublic | null }>("/calls", "POST", { identity, on, channel })
}

export async function asrTest(wav: Blob) {
  const res = await request("/console/asr/test", { method: "POST", body: wav, headers: { "content-type": "audio/wav" } })
  return (await res.json()) as { text: string; asr_ms: number; audio_s: number; error: string | null; model: string }
}

// One turn with the graph steps (`?steps=1`): yields step events as the nodes finish, chunks as the reply streams.
export async function* streamSteps(sessionId: string, text: string): AsyncGenerator<ConsoleEvent> {
  const res = await request(`/calls/${encodeURIComponent(sessionId)}/turns?steps=1`, { method: "POST", body: JSON.stringify({ text }) })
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
      for (const line of frame.split("\n")) if (line.startsWith("data: ")) yield JSON.parse(line.slice(6)) as ConsoleEvent
    }
  }
}

export const NODE_LABEL: Record<string, string> = {
  perceive: "Nghe & che PII",
  retrieve: "Tra tri thức (RAG)",
  route: "Định tuyến ý định",
  turn: "Soạn lượt",
  tools: "Chạy tool",
  agent: "Agent trả lời",
  guard: "Guard",
  approve: "Duyệt tool",
}
