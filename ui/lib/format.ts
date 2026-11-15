// Display helpers: numbers come from the backend as-is, only the formatting lives here.
export function vnd(value: unknown): string {
  return typeof value === "number" ? `${value.toLocaleString("vi-VN")}đ` : String(value ?? "")
}

export function ms(value: number | null | undefined): string {
  if (value === null || value === undefined) return "–"
  return value >= 1000 ? `${(value / 1000).toFixed(1)} s` : `${value} ms`
}

export function identityLabel(identity: { phone?: string; zalo_id?: string; fb_id?: string }): string {
  if (identity.phone) return identity.phone
  if (identity.zalo_id) return `Zalo ${identity.zalo_id}`
  if (identity.fb_id) return `FB ${identity.fb_id}`
  return "?"
}

export const OUTCOME_LABEL: Record<string, string> = {
  chot_don: "Chốt đơn",
  hen_goi_lai: "Hẹn gọi lại",
  chuyen_may: "Chuyển máy",
  tu_choi: "Từ chối",
  khac: "Khác",
}

export const CHANNEL_LABEL: Record<string, string> = {
  hotline: "Hotline",
  chat_fanpage: "Fanpage",
  zalo_oa: "Zalo OA",
  web_chat: "Web chat",
}

export function who(customer: { name?: string; honorific?: string; status?: string } | null | undefined): string {
  if (!customer) return "Khách mới"
  if (customer.status === "known" && customer.name) return [customer.honorific, customer.name].filter(Boolean).join(" ")
  if (customer.status === "ambiguous") return "Chưa rõ ai gọi"
  return "Khách mới"
}
