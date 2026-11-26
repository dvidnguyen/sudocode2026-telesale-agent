// Dashboard page (docs/specs/dashboard-page.md): types of /dashboard/* and their fetchers.
// Kept apart from lib/types.ts so the page merges cleanly with other branches.
import { gwGet } from "@/lib/api"

export type RoleUsage = { input: number; output: number; cached: number; calls: number }
export type Percentiles = { n: number; p50_ms: number | null; p95_ms: number | null }

export type CopilotCounts = {
  turns: number
  as_is: number
  edited: number
  own_words: number
  sent_with_alerts: number
  fixes: number
  tones: number
  approved: number
  approved_edited: number
  refused: number
}

export type OpsSummary = {
  window: { days: number; from: string; to: string }
  totals: {
    calls: number
    ended: number
    open: number
    closed: number
    close_rate: number | null
    handoffs: number
    identified: number
    cost_per_call_usd: number | null
  }
  by_day: { date: string; total: number; channels: Record<string, number> }[]
  by_channel: Record<string, number>
  outcomes: Record<string, number>
  latency: { ttft: Percentiles; ttft_content: Percentiles; total: Percentiles; turns: number; max_total_ms: number | null }
  turn_kinds: { clean: number; regenerated: number; fallback: number }
  previous: { from: string; to: string; calls: number; close_rate: number | null; handoffs: number; cost_per_call_usd: number | null }
  cost: {
    per_call_mean_usd: number | null
    per_call_p95_usd: number | null
    total_usd: number | null
    calls_priced: number
    calls_unpriced: number
    by_role: Record<string, RoleUsage>
  }
  handoffs: { session_id: string; started_at: string; channel: string; customer_id: string | null; reason: string | null; ended: boolean }[]
  tickets: {
    fallback_turns: number
    fallback_by_kind: Record<string, number>
    guard: { regenerate: number; fallback: number; flag: number }
    guard_kinds: Record<string, number>
    c5: { total: number; by_status: Record<string, number>; by_source: Record<string, number>; error?: string }
    knowledge_gaps: { total: number; approved: number; pending: number; by_category: Record<string, number>; error?: string }
  }
  copilot?: { total: CopilotCounts; staff: (CopilotCounts & { author: string | null })[] }
  integrations?: {
    google_calendar: {
      configured: boolean; server: string; sync: boolean; slot_check: boolean
      events?: { synced: number; moved: number; failed: number; retrying: number }
    }
    google_sheets: {
      configured: boolean; server: string; checked_at: string | null; error: string | null
      counts: { match: number; mismatch: number; missing: number; extra: number; unreadable: number } | null
    }
  }
}

export type EvalRunRef = { name: string; date: string | null; n_scenarios: number | null; has_baseline: boolean; note: string | null }

export type MetricRow = {
  label: string
  key: string
  system: number | null
  baseline: number | null
  threshold: string | null
  pass: boolean | null
}

export type RunCost = {
  model: string | null
  priced: boolean
  price_usd_per_1m: [number, number] | null
  per_call_mean_usd: number | null
  per_call_p95_usd: number | null
  calls: number
  all_roles: boolean
  by_role: Record<string, RoleUsage & { usd: number }>
}

export type CallsToClose = { value: number | null; n_closed: number | null; n_scenarios: number | null }
export type TaskSuccess = { value: number | null; passed: number | null; total: number | null }

export type EvalRun = {
  name: string
  date: string | null
  n_scenarios: number | null
  note: string | null
  rows: MetricRow[]
  comparison: Record<string, number | boolean> | null
  calls_to_close: { system: CallsToClose; baseline: CallsToClose | null }
  task_success: { system: TaskSuccess; baseline: TaskSuccess | null }
  latency_warning: string | null
  cost: { system: RunCost | null; baseline: RunCost | null }
  rag: {
    variant: string
    "recall@3": number | null
    "recall@3_hits": string | null
    "recall@5": number | null
    "recall@5_hits": string | null
    "multi_hop_full_recall@5": number | null
    "multi_hop_full_recall@5_hits": string | null
    n_questions: number | null
  } | null
  tool_call_accuracy: number | null
}

export function getOps(days: number) {
  return gwGet<OpsSummary>(`/dashboard/ops?days=${days}`)
}

export function listEvalRuns() {
  return gwGet<{ runs: EvalRunRef[]; default: string | null }>("/dashboard/eval/runs")
}

export function getEvalRun(name: string) {
  return gwGet<EvalRun>(`/dashboard/eval/runs/${encodeURIComponent(name)}`)
}

// Channels in a fixed slot order (color follows the channel, never its rank); unknown ones fold into "other".
export const CHANNEL_ORDER = ["hotline", "chat_fanpage", "zalo_oa", "web_chat", "other"] as const
export const CHANNEL_COLOR: Record<string, string> = {
  hotline: "var(--viz-1)",
  chat_fanpage: "var(--viz-2)",
  zalo_oa: "var(--viz-3)",
  web_chat: "var(--viz-4)",
  other: "var(--viz-other)",
}

export const OUTCOME_COLOR: Record<string, string> = {
  chot_don: "var(--viz-1)",
  hen_goi_lai: "var(--viz-2)",
  tu_choi: "var(--viz-3)",
  chuyen_may: "var(--viz-4)",
  khac: "var(--viz-other)",
  khong_ro: "color-mix(in srgb, var(--viz-other) 60%, transparent)",
  chua_ket_thuc: "color-mix(in srgb, var(--viz-other) 34%, transparent)",
}

export const OUTCOME_ORDER = ["chot_don", "hen_goi_lai", "tu_choi", "chuyen_may", "khac", "khong_ro", "chua_ket_thuc"]
export const ROLE_COLOR: Record<string, string> = {
  agent: "var(--viz-1)",
  decider: "var(--viz-2)",
  observer: "var(--viz-3)",
  extractor: "var(--viz-4)",
}
export const ROLE_LABEL: Record<string, string> = {
  agent: "Agent (trả lời)",
  decider: "Decider (nhận diện)",
  observer: "Observer (ghi chú lượt)",
  extractor: "Extractor (tổng hợp cuối cuộc)",
  other: "Khác",
}

export function usd(value: number | null | undefined, digits = 4): string {
  return value === null || value === undefined ? "–" : `$${value.toFixed(digits)}`
}

export function pct(value: number | null | undefined): string {
  return value === null || value === undefined ? "–" : `${value.toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`
}

export function tokens(n: number): string {
  return n >= 1_000_000 ? `${(n / 1_000_000).toFixed(2)}M` : n >= 1000 ? `${(n / 1000).toFixed(1)}K` : String(n)
}
