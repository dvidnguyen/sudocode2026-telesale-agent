// Customers page (docs/specs/customers-page.md): types of the gateway and fetchers.
import { gwDelete, gwGet } from "@/lib/api"

export type CustomerRow = {
  customer_id: string
  name: string | null
  honorific: string | null
  phone: string | null
  region: string | null
  source: "crm" | "new"
  n_calls: number
  last_call: string | null
  last_outcome: string | null
  n_facts: number
  n_stale: number
  forgotten: boolean
}

export type ProfileFact = {
  key: string
  value: string
  observed_at: string
  age_days: number
  ttl_days: number | null
  stale: boolean
  source_session_id: string | null
}

export type CustomerDetail = {
  customer_id: string
  name: string | null
  honorific: string | null
  phone: string | null
  region: string | null
  channels: { zalo: boolean; facebook: boolean }
  orders: { order_id: string | null; status: string | null }[]
  forgotten_on: string | null
  facts: ProfileFact[]
  superseded: { key: string; value: string; observed_at: string }[]
  episodes: { session_id: string; channel: string; call_date: string; summary: string | null; outcome: string | null }[]
  open_items: { type?: string; text?: string; [k: string]: unknown }[]
}

export function listCustomers(q?: string) {
  const query = q?.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""
  return gwGet<{ items: CustomerRow[]; total: number }>(`/customers${query}`)
}

export function getCustomer(customerId: string) {
  return gwGet<CustomerDetail>(`/customers/${encodeURIComponent(customerId)}`)
}

export function forgetFact(customerId: string, key: string) {
  return gwDelete<{ ok: boolean; deleted: number }>(
    `/customers/${encodeURIComponent(customerId)}/facts/${encodeURIComponent(key)}`,
  )
}

export function forgetCustomer(customerId: string) {
  return gwDelete<{ ok: boolean; deleted: number }>(`/customers/${encodeURIComponent(customerId)}`)
}
