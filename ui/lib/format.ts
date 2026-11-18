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

export const C5_PRIMARY_CATEGORY_LABEL: Record<"knowledge_gap" | "retrieval" | "tool" | "unclear", string> = {
  knowledge_gap: "TH1: Thiếu thông tin",
  retrieval: "TH2: Tìm nhầm tài liệu",
  tool: "TH3: Lỗi công cụ tra cứu",
  unclear: "TH4: Ngoài phạm vi",
}

export const C5_CATEGORY_LABEL: Record<string, string> = {
  ...C5_PRIMARY_CATEGORY_LABEL,
  handoff: "TH1: Thiếu thông tin",
}

export const C5_CATEGORY_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  knowledge_gap: "default",
  handoff: "default",
  retrieval: "outline",
  tool: "destructive",
  unclear: "secondary",
}

export const FEEDBACK_REASON_LABEL: Record<string, string> = {
  thieu_kien_thuc: "Thiếu kiến thức hoặc chính sách",
  sai_gia_km: "Sai giá hoặc khuyến mãi",
  loi_tool: "Lỗi tra cứu hoặc tồn kho",
  hoi_lai_hoac_dai: "Hỏi lại thông tin hoặc dài dòng",
  khac: "Lý do khác",
}

export const QA_STATUS_LABEL: Record<string, string> = {
  open: "Mới ghi nhận",
  triaged: "Chờ chỉnh sửa",
  approved: "Đã duyệt sửa",
  rejected: "Từ chối",
  applied: "Đã sửa xong",
  verified: "Đã kiểm tra lại",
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
  knowledge_gap: "Thiếu thông tin",
  retrieval: "Tìm tài liệu chưa trúng",
  tool: "Lỗi tra giá hoặc tồn kho",
  prompt: "Câu chữ hoặc quy trình",
  guard_false_positive: "Bộ lọc chặn nhầm",
  guard_ok: "Bộ lọc hoạt động đúng",
  label_error: "Nhầm tiêu chí đánh giá",
  handoff: "Cần chuyển nhân viên",
  unclear: "Ngoài phạm vi hoặc chưa rõ",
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
  tool_desc: "Cập nhật hướng dẫn công cụ",
  prompt: "Chỉnh kịch bản trả lời",
  code_guard: "Điều chỉnh bộ lọc an toàn",
  retrieval: "Cải thiện tìm kiếm tài liệu",
  rag_doc: "Bổ sung sổ tay kiến thức",
  none: "Không cần chỉnh sửa",
}

export const QA_TRIGGER_LABEL: Record<string, string> = {
  guard_fallback: "Phải dùng câu thay thế",
  guard_regenerate: "Chặn kịp từ bản nháp",
  guard_flag: "Cảnh báo từ bộ lọc",
  jev_flag: "Cảnh báo kiểm tra chéo",
  tool_error: "Công cụ tra cứu gặp lỗi",
  tool_empty: "Tìm kiếm không ra sản phẩm",
  turn_error: "Sự cố kết nối hệ thống",
  ui_feedback: "Đánh giá chưa đạt từ nhân viên",
  manual: "Ghi nhận thủ công",
}

export function sourceOriginLabel(scenario?: string | null, callName?: string | null, fallback?: string | null): string {
  if (!scenario || scenario.startsWith("ui:") || fallback === "ui_proposal" || fallback === "ui") {
    return "Cuộc gọi trực tiếp"
  }
  const match = /^call_(\d+)$/i.exec(callName ?? "")
  if (match) {
    return `Kịch bản ${scenario} (Lần ${match[1]})`
  }
  return `Kịch bản ${scenario}`
}

export function humanRouteLabel(value?: string | null): string {
  if (!value) return ""
  const map: Record<string, string> = {
    chuyen_may: "Chuyển nhân viên",
    tu_van: "Tư vấn sản phẩm",
    dat_hang: "Đặt hàng",
    tra_cuu_don: "Tra cứu đơn hàng",
    doi_tra: "Đổi trả",
    bao_hanh: "Bảo hành",
    hoi_gia: "Hỏi giá và khuyến mãi",
    guard: "Bộ lọc an toàn",
  }
  return map[value] ?? value.replace(/_/g, " ")
}
