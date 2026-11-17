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

// "vừa xong", "5 phút trước", "3 ngày trước" for list rows; the exact time stays in the tooltip / detail.
export function relativeTime(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return ""
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return iso
  const s = Math.max(0, Math.round((now - t) / 1000))
  if (s < 60) return "vừa xong"
  const m = Math.round(s / 60)
  if (m < 60) return `${m} phút trước`
  const h = Math.round(m / 60)
  if (h < 24) return `${h} giờ trước`
  return `${Math.round(h / 24)} ngày trước`
}

export function timeOfDay(iso: string | null | undefined): string {
  if (!iso) return ""
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso.slice(11, 16) : d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })
}

export const STATUS_LABEL = { open: "Đang mở", ended: "Xử lý xong" } as const

export function usd(value: number | null | undefined, digits = 4): string {
  return typeof value === "number" ? `$${value.toFixed(digits)}` : "–"
}

export const KIND_LABEL: Record<string, string> = { chat: "chat", judge: "judge", embedding: "embedding" }
export const ROLE_LABEL: Record<string, string> = {
  agent: "Agent · trả lời khách",
  decider: "Decider · nhận diện khách",
  observer: "Observer · trích lượt",
  extractor: "Extractor · tóm tắt cuối cuộc",
  judge: "Judge · Jev chấm",
}
export const JUDGE_MODE_LABEL: Record<string, string> = { off: "Tắt", shadow: "Shadow (chỉ ghi)", on: "Bật" }

export const KB_STATUS_LABEL: Record<string, string> = { hieu_luc: "Hiệu lực", het_hieu_luc: "Hết hiệu lực", noi_bo: "Nội bộ", an: "Ẩn" }
export const KB_STATUS_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = { hieu_luc: "secondary", het_hieu_luc: "outline", noi_bo: "destructive", an: "outline" }

export function pct(value: number | null | undefined): string {
  return typeof value === "number" ? `${value.toFixed(1)}%` : "–"
}

export const C5_CATEGORY_LABEL: Record<string, string> = {
  knowledge_gap: "Thiếu kiến thức",
  retrieval: "Lỗi truy hồi",
  tool: "Lỗi tool",
  unclear: "Ngoài phạm vi / Mơ hồ",
  handoff: "Chuyển người thật",
}

export const C5_CATEGORY_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  knowledge_gap: "default",
  retrieval: "outline",
  tool: "destructive",
  unclear: "secondary",
  handoff: "outline",
}

export const FEEDBACK_REASON_LABEL: Record<string, string> = {
  thieu_kien_thuc: "Thiếu kiến thức / chính sách",
  sai_gia_km: "Sai giá hoặc khuyến mãi",
  loi_tool: "Lỗi gọi tool / tồn kho",
  hoi_lai_hoac_dai: "Hỏi lại thông tin hoặc dài dòng",
  khac: "Khác",
}

export const QA_STATUS_LABEL: Record<string, string> = {
  open: "Mới (open)",
  triaged: "Cần sửa tầng",
  approved: "Đã duyệt sửa",
  rejected: "Từ chối (đóng)",
  applied: "Đã áp dụng",
  verified: "Đã kiểm chứng",
}

export const QA_STATUS_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  open: "outline",
  triaged: "secondary",
  approved: "default",
  rejected: "outline",
  applied: "secondary",
  verified: "secondary",
}

export const QA_CATEGORY_LABEL: Record<string, string> = {
  knowledge_gap: "Thiếu kiến thức (KB)",
  retrieval: "RAG tìm trượt",
  tool: "Lỗi tool / tham số",
  prompt: "Prompt / hướng dẫn",
  guard_false_positive: "Guard bắt nhầm",
  guard_ok: "Guard chạy đúng",
  label_error: "Sai nhãn kịch bản",
  handoff: "Chuyển chuyên viên",
  unclear: "Ngoài phạm vi / Mơ hồ",
}

export const QA_CATEGORY_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  knowledge_gap: "default",
  retrieval: "outline",
  tool: "destructive",
  prompt: "secondary",
  guard_false_positive: "destructive",
  guard_ok: "outline",
  label_error: "outline",
  handoff: "outline",
  unclear: "secondary",
}

export const QA_FIX_LAYER_LABEL: Record<string, string> = {
  tool_desc: "Mô tả tool / tham số",
  prompt: "Prompt / Playbook",
  code_guard: "Code / Guard",
  retrieval: "Truy hồi RAG",
  rag_doc: "Tài liệu RAG (M1)",
  none: "Không cần sửa",
}

export const QA_TRIGGER_LABEL: Record<string, string> = {
  guard_fallback: "Guard Fallback",
  guard_regenerate: "Guard Chặn Nháp",
  guard_flag: "Guard Cờ QA",
  jev_flag: "Jev Cảnh Báo",
  tool_error: "Tool Trả Lỗi",
  tool_empty: "Tool Rỗng Bất Thường",
  turn_error: "Lỗi Hệ Thống",
  ui_feedback: "Feedback 👎 UI",
  manual: "Tạo Thủ Công",
}
