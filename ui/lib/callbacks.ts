// Callbacks page (docs/specs/callbacks-page.md): types of the gateway and fetcher.
import { gwGet } from "@/lib/api"

export type CallbackRow = {
  callback_id: string | null
  callback_at: string
  moved_from: string | null
  note: string | null
  phone: string | null
  customer_id: string | null
  name: string | null
  honorific: string | null
  created_at: string
  status: "upcoming" | "overdue"
  calendar: "synced" | "moved" | "error" | null
}

export type CallbackList = { items: CallbackRow[]; total: number; counts: { upcoming: number; overdue: number } }

export function listCallbacks(status?: "upcoming" | "overdue") {
  return gwGet<CallbackList>(`/callbacks${status ? `?status=${status}` : ""}`)
}
