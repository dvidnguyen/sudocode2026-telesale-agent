"use client"

import * as React from "react"
import {
  CheckCircle2,
  ChevronDown,
  Code2,
  Eye,
  RefreshCw,
  RotateCcw,
  Search,
  Settings2,
  ShieldAlert,
  ShieldCheck,
  Wrench,
  XCircle,
} from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import { ApiError, decideQaTicket, getQaTicketContext, syncQaTickets } from "@/lib/api"
import {
  OUTCOME_LABEL,
  QA_CATEGORY_LABEL,
  QA_CATEGORY_VARIANT,
  QA_FIX_LAYER_LABEL,
  QA_STATUS_LABEL,
  QA_STATUS_VARIANT,
  QA_TRIGGER_LABEL,
  sourceOriginLabel,
} from "@/lib/format"
import type { QaFixLayer, QaTicket, QaTicketCategory, QaTicketContext, QaTicketSummary } from "@/lib/types"

const DEFAULT_LAYER_BY_CAT: Record<QaTicketCategory, QaFixLayer> = {
  knowledge_gap: "rag_doc",
  retrieval: "retrieval",
  tool: "tool_desc",
  prompt: "prompt",
  guard_false_positive: "code_guard",
  guard_ok: "none",
  label_error: "none",
  handoff: "prompt",
  unclear: "none",
}

const IMPACT_FILTER = {
  all: "Mọi mức tác động",
  heard_wrong: "Khách đã nghe câu chưa chuẩn",
  blocked_draft: "Đã chặn kịp trước khi gửi",
} as const

const TRIGGER_FILTER = { all: "Mọi nguồn phát hiện", ...QA_TRIGGER_LABEL } as const
const CAT_FILTER = { all: "Mọi nguyên nhân", ...QA_CATEGORY_LABEL } as const
const STATUS_FILTER = { all: "Mọi trạng thái", ...QA_STATUS_LABEL } as const

function compactArgs(args: Record<string, unknown>): string {
  const entries = Object.entries(args).slice(0, 3)
  if (!entries.length) return ""
  return entries
    .map(([k, v]) => {
      const s = typeof v === "string" ? v : JSON.stringify(v)
      return `${k}=${s.length > 60 ? `${s.slice(0, 60)}…` : s}`
    })
    .join(", ")
}

function cleanTextForDisplay(value?: string | null): string {
  if (!value) return ""
  return value.replace(/\s*\([a-z0-9_.,\s]+\)/gi, (m) => (m.includes("_") ? "" : m)).trim()
}

function QaTicketSheet({
  ticket,
  onUpdated,
  onNotice,
  onError,
}: {
  ticket: QaTicket
  onUpdated: () => void
  onNotice: (msg: string) => void
  onError: (msg: string) => void
}) {
  const initialCat = ticket.confirmed_category ?? ticket.suggested_category
  const [category, setCategory] = React.useState<QaTicketCategory>(initialCat)
  const [fixLayer, setFixLayer] = React.useState<QaFixLayer>(ticket.fix_layer ?? ticket.proposed_fix_layer ?? DEFAULT_LAYER_BY_CAT[initialCat])
  const [targetFiles, setTargetFiles] = React.useState((ticket.target_files ?? []).join(", "))
  const [riskNote, setRiskNote] = React.useState(ticket.risk_note ?? "")
  const [regressionRef, setRegressionRef] = React.useState(ticket.regression_test_ref ?? "")
  const [traceRef, setTraceRef] = React.useState(ticket.trace_ref ?? "")
  const [rationale, setRationale] = React.useState(ticket.decision_rationale ?? "")
  const [pushToM1, setPushToM1] = React.useState(false)
  const [goldenSet, setGoldenSet] = React.useState(ticket.verified_golden_set ?? "eval/testsets/public")
  const [rollbackRef, setRollbackRef] = React.useState(ticket.rollback_ref ?? ticket.git_revision ?? "")
  const [verifyNote, setVerifyNote] = React.useState(ticket.verification_note ?? "")
  const [showTech, setShowTech] = React.useState(false)
  const [showAdvForm, setShowAdvForm] = React.useState(false)
  const [busy, setBusy] = React.useState(false)

  const [ctxState, setCtxState] = React.useState<{ id: string; data: QaTicketContext | null } | null>(null)
  const context = ctxState?.id === ticket.id ? ctxState.data : null
  const ctxLoading = ctxState?.id !== ticket.id

  React.useEffect(() => {
    let cancelled = false
    getQaTicketContext(ticket.id)
      .then((res) => {
        if (!cancelled) setCtxState({ id: ticket.id, data: res })
      })
      .catch(() => {
        if (!cancelled) setCtxState({ id: ticket.id, data: null })
      })
    return () => {
      cancelled = true
    }
  }, [ticket.id])

  function handleCategoryChange(next: QaTicketCategory) {
    setCategory(next)
    setFixLayer(DEFAULT_LAYER_BY_CAT[next])
  }

  async function submitDecision(decision: "approve" | "request_revision" | "reject" | "mark_applied" | "mark_verified") {
    if (!rationale.trim()) return
    setBusy(true)
    try {
      const updated = await decideQaTicket(ticket.id, {
        decision,
        rationale: rationale.trim(),
        confirmed_category: category,
        fix_layer: fixLayer,
        target_files: targetFiles
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        risk_note: riskNote.trim() || undefined,
        regression_test_ref: regressionRef.trim() || undefined,
        trace_ref: traceRef.trim() || undefined,
        verification_note: verifyNote.trim() || undefined,
        verified_golden_set: goldenSet.trim() || undefined,
        rollback_ref: rollbackRef.trim() || undefined,
        push_to_m1: pushToM1 && category === "knowledge_gap" && decision === "approve",
      })
      onUpdated()
      onNotice(
        updated.linked_gap_id
          ? `Đã duyệt phiếu kiểm tra và chuyển câu hỏi sang mục Bổ sung kiến thức.`
          : `Đã lưu quyết định xử lý: ${QA_STATUS_LABEL[updated.status] ?? updated.status}.`,
      )
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể lưu quyết định cho phiếu kiểm tra.")
    } finally {
      setBusy(false)
    }
  }

  const originDesc = `${sourceOriginLabel(ticket.scenario, ticket.call_name, ticket.source_kind)}${
    ticket.turn !== null ? ` · Lượt ${ticket.turn}` : ""
  }`

  return (
    <SheetContent className="flex w-full flex-col gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-5xl">
      <SheetHeader className="border-b">
        <div className="flex flex-wrap items-center gap-2 pr-8">
          <SheetTitle className="text-base">Phiếu kiểm tra chất lượng</SheetTitle>
          <Badge variant={QA_STATUS_VARIANT[ticket.status] ?? "outline"}>{QA_STATUS_LABEL[ticket.status] ?? ticket.status}</Badge>
          <Badge variant={ticket.customer_heard_wrong ? "destructive" : "secondary"}>
            {ticket.customer_heard_wrong ? "Khách đã nghe câu chưa chuẩn" : "Đã chặn kịp từ bản nháp"}
          </Badge>
          {ticket.repeat_count > 1 ? <Badge variant="outline">Lặp {ticket.repeat_count} lần</Badge> : null}
        </div>
        <SheetDescription>{originDesc}</SheetDescription>
      </SheetHeader>

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-auto md:grid-cols-[1.2fr_0.8fr] md:overflow-hidden">
        <div className="flex flex-col gap-4 border-b p-4 md:min-h-0 md:overflow-auto md:border-r md:border-b-0">
          {/* Plain-language Summary */}
          <div
            className={
              ticket.customer_heard_wrong
                ? "rounded-lg border border-destructive/40 bg-destructive/5 p-3.5 text-xs"
                : "rounded-lg border border-amber-500/40 bg-amber-500/5 p-3.5 text-xs"
            }
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-foreground">{cleanTextForDisplay(ticket.impact_summary)}</span>
              <Badge variant={QA_CATEGORY_VARIANT[ticket.suggested_category] ?? "outline"}>
                Gợi ý: {QA_CATEGORY_LABEL[ticket.suggested_category] ?? ticket.suggested_category}
              </Badge>
            </div>
            {ticket.diagnosis_note ? (
              <p className="mt-1.5 text-muted-foreground">
                {ticket.diagnosis_note.replace("Chẩn đoán máy đề xuất (chưa xác nhận): ", "")}
              </p>
            ) : null}
          </div>

          {/* Customer / Draft / Final Reply */}
          <div className="flex flex-col gap-2">
            <p className="text-xs font-medium text-muted-foreground">Nội dung trao đổi tại thời điểm phát hiện</p>
            <div className="rounded-md bg-muted p-3 text-xs">
              <span className="font-semibold text-foreground">Khách hàng hỏi: </span>
              <span className="whitespace-pre-wrap">{ticket.customer_text || "(kết thúc cuộc gọi)"}</span>
            </div>
            {ticket.draft_agent_text ? (
              <div className="rounded-md border border-amber-500/50 bg-amber-500/5 p-3 text-xs">
                <p className="mb-1 font-semibold text-amber-700 dark:text-amber-300">Câu trợ lý định nói (đã bị bộ lọc giữ lại):</p>
                <p className="whitespace-pre-wrap">{ticket.draft_agent_text}</p>
              </div>
            ) : null}
            <div className="rounded-md border p-3 text-xs">
              <span className="font-semibold text-foreground">Câu trả lời gửi tới khách: </span>
              <span className="whitespace-pre-wrap text-muted-foreground">{ticket.final_agent_text || "(không có phản hồi)"}</span>
            </div>
          </div>

          {/* Full Conversation Context */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-muted-foreground">Bối cảnh các lượt trong cuộc gọi</p>
              {context?.outcome ? (
                <Badge variant="outline">Kết quả: {OUTCOME_LABEL[context.outcome] ?? context.outcome}</Badge>
              ) : null}
            </div>
            {ctxLoading ? (
              <Skeleton className="h-20" />
            ) : !context?.available ? (
              <p className="rounded-md border border-dashed p-3 text-xs text-muted-foreground">
                {context?.reason === "restricted"
                  ? "Cuộc gọi này đã được xóa dữ liệu theo yêu cầu riêng tư của khách."
                  : "Không có thêm lượt trao đổi khác ngoài nội dung phía trên."}
              </p>
            ) : (
              <div className="flex flex-col gap-2">
                {context.turns.map((t) => {
                  const isHit = ticket.turn === t.turn
                  return (
                    <div
                      key={t.turn}
                      className={
                        isHit
                          ? "rounded-md border-2 border-amber-500/60 bg-amber-500/5 p-2.5 text-xs"
                          : "rounded-md border p-2.5 text-xs"
                      }
                    >
                      <div className="mb-1 flex items-center gap-1.5 font-medium">
                        <span>Lượt {t.turn}</span>
                        {isHit ? <Badge variant="default">Lượt xảy ra sự cố</Badge> : null}
                      </div>
                      <p className="whitespace-pre-wrap">
                        <span className="font-medium">Khách hàng: </span>
                        {t.customer_text || <span className="italic text-muted-foreground">(kết thúc cuộc gọi)</span>}
                      </p>
                      <p className="mt-1 whitespace-pre-wrap text-muted-foreground">
                        <span className="font-medium text-foreground">Trợ lý: </span>
                        {t.agent_text}
                      </p>
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          {/* Collapsible Technical Details */}
          <Collapsible open={showTech} onOpenChange={setShowTech}>
            <CollapsibleTrigger render={<Button type="button" variant="outline" size="xs" className="w-fit" />}>
              <Code2 data-icon="inline-start" />
              {showTech ? "Ẩn chi tiết kỹ thuật" : "Xem chi tiết kỹ thuật"}
              <ChevronDown className={showTech ? "ml-1 size-3.5 rotate-180 transition-transform" : "ml-1 size-3.5 transition-transform"} />
            </CollapsibleTrigger>

            <CollapsibleContent className="mt-3 flex flex-col gap-3 rounded-lg border bg-muted/30 p-3 text-xs">
              <div className="grid gap-1.5 sm:grid-cols-2">
                <div className="break-all">
                  <span className="text-muted-foreground">Mã phiếu: </span>
                  <span className="font-mono">{ticket.id}</span>
                </div>
                <div>
                  <span className="text-muted-foreground">Nguồn kích hoạt: </span>
                  <span>{QA_TRIGGER_LABEL[ticket.trigger_source] ?? ticket.trigger_source}</span>
                </div>
                <div>
                  <span className="text-muted-foreground">Mã nguồn / Bảng giá: </span>
                  <span className="font-mono">{ticket.git_revision ?? "–"} · {ticket.catalog_version ?? "–"}</span>
                </div>
                <div>
                  <span className="text-muted-foreground">Playbook / Đợt chạy: </span>
                  <span className="font-mono">{ticket.playbook_version ?? "–"} · {ticket.run_dir ?? ticket.run_id ?? "–"}</span>
                </div>
                <div className="sm:col-span-2 break-all">
                  <span className="text-muted-foreground">Đường dẫn nhật ký: </span>
                  {ticket.trace_ref?.startsWith("http") || ticket.trace_ref?.startsWith("/") ? (
                    <a href={ticket.trace_ref} target="_blank" rel="noreferrer" className="font-mono text-primary hover:underline">
                      {ticket.trace_ref}
                    </a>
                  ) : (
                    <span className="font-mono">{ticket.trace_ref ?? "–"}</span>
                  )}
                </div>
                {ticket.linked_gap_id ? (
                  <div className="sm:col-span-2 break-all">
                    <span className="text-muted-foreground">Đã liên kết sang mục kiến thức: </span>
                    <span className="font-mono font-medium">{ticket.linked_gap_id}</span>
                  </div>
                ) : null}
              </div>

              {ticket.tool_calls.length > 0 || ticket.guard_notes.length > 0 || ticket.retrieved_docs.length > 0 ? (
                <div className="flex flex-col gap-2 rounded-md border bg-background p-2.5">
                  <p className="font-medium text-muted-foreground">Công cụ đã chạy, tài liệu &amp; cảnh báo</p>
                  {ticket.tool_calls.map((tc, i) => (
                    <div key={i} className="flex flex-col gap-0.5 border-l-2 border-muted pl-2 text-[11px]">
                      <Badge
                        variant="outline"
                        className={
                          tc.status === "error"
                            ? "h-auto w-fit max-w-full whitespace-normal break-all border-destructive/50 py-0.5 font-mono text-destructive"
                            : tc.status === "empty"
                              ? "h-auto w-fit max-w-full whitespace-normal break-all border-amber-500/50 py-0.5 font-mono text-amber-700 dark:text-amber-300"
                              : "h-auto w-fit max-w-full whitespace-normal break-all py-0.5 font-mono"
                        }
                      >
                        {tc.name}
                        {compactArgs(tc.args) ? `(${compactArgs(tc.args)})` : ""}
                      </Badge>
                      <span className="break-words text-muted-foreground">Kết quả: {tc.summary}</span>
                    </div>
                  ))}
                  {ticket.retrieved_docs.length > 0 ? (
                    <div className="flex flex-wrap items-center gap-1 pt-1">
                      <span className="font-medium">Tài liệu kéo lên:</span>
                      {ticket.retrieved_docs.map((d, idx) => (
                        <Badge key={idx} variant="secondary" className="font-mono text-[10px]">
                          {d.chunk_id || d.title || "doc"}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                  {ticket.guard_notes.map((g, gi) => (
                    <div key={gi} className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] text-muted-foreground">
                      <Badge variant="outline" className="font-mono text-[10px]">
                        {g.source ?? `guard:${g.action ?? "event"}`}
                      </Badge>
                      <span>{(g.kinds ?? g.findings ?? []).join(", ") || "flagged"}</span>
                    </div>
                  ))}
                </div>
              ) : null}

              {ticket.proposed_fix_note ? (
                <p className="text-muted-foreground">
                  <span className="font-medium text-foreground">Gợi ý hướng sửa kỹ thuật: </span>
                  {ticket.proposed_fix_note}
                </p>
              ) : null}
            </CollapsibleContent>
          </Collapsible>
        </div>

        {/* Right Pane: Clean Decision Form */}
        <div className="flex flex-col justify-between gap-4 p-4 md:min-h-0 md:overflow-auto">
          <div className="flex flex-col gap-4">
            <div className="rounded-md border bg-muted/40 p-3 text-xs text-muted-foreground">
              <p className="font-semibold text-foreground">Hướng dẫn xử lý</p>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                <li><strong>Duyệt:</strong> Xác nhận nguyên nhân và hướng khắc phục phù hợp để đội kỹ thuật xử lý.</li>
                <li><strong>Sửa lại:</strong> Chỉnh lại nhóm nguyên nhân hoặc cách khắc phục đúng gốc rễ hơn.</li>
                <li><strong>Từ chối:</strong> Hệ thống đã hoạt động đúng quy định hoặc chặn lỗi kịp trước khi gửi khách.</li>
              </ul>
            </div>

            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="qa-cat">Nguyên nhân gốc</FieldLabel>
                <Select items={QA_CATEGORY_LABEL} value={category} onValueChange={(v) => v && handleCategoryChange(v as QaTicketCategory)}>
                  <SelectTrigger id="qa-cat" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {Object.entries(QA_CATEGORY_LABEL).map(([k, label]) => (
                        <SelectItem key={k} value={k}>
                          {label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>

              <Field>
                <FieldLabel htmlFor="qa-layer">Hướng xử lý đề xuất</FieldLabel>
                <Select items={QA_FIX_LAYER_LABEL} value={fixLayer} onValueChange={(v) => v && setFixLayer(v as QaFixLayer)}>
                  <SelectTrigger id="qa-layer" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {Object.entries(QA_FIX_LAYER_LABEL).map(([k, label]) => (
                        <SelectItem key={k} value={k}>
                          {label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
                <FieldDescription>Chọn đúng tầng để khắc phục triệt để thay vì sửa chắp vá.</FieldDescription>
              </Field>

              {category === "knowledge_gap" && !ticket.linked_gap_id ? (
                <label className="flex cursor-pointer items-center gap-2 rounded-md border p-2.5 text-xs">
                  <input
                    type="checkbox"
                    className="size-4 accent-primary"
                    checked={pushToM1}
                    onChange={(e) => setPushToM1(e.target.checked)}
                  />
                  <span>Khi bấm Duyệt, chuyển câu hỏi này sang mục Bổ sung kiến thức</span>
                </label>
              ) : null}

              <Field>
                <FieldLabel htmlFor="qa-rationale">Nhận xét và lý do quyết định</FieldLabel>
                <Textarea
                  id="qa-rationale"
                  rows={3}
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                  placeholder="Ghi ngắn gọn lý do duyệt, cần sửa điểm nào hoặc vì sao từ chối..."
                />
              </Field>
            </FieldGroup>

            {/* Collapsible Optional Dev/Verification Metadata */}
            <Collapsible open={showAdvForm} onOpenChange={setShowAdvForm}>
              <CollapsibleTrigger render={<Button type="button" variant="ghost" size="xs" className="px-1 text-muted-foreground" />}>
                <Settings2 data-icon="inline-start" />
                {showAdvForm ? "Ẩn thông tin ghi nhận cho kỹ thuật" : "Thông tin bổ sung cho kỹ thuật (tuỳ chọn)"}
                <ChevronDown className={showAdvForm ? "ml-1 size-3.5 rotate-180 transition-transform" : "ml-1 size-3.5 transition-transform"} />
              </CollapsibleTrigger>

              <CollapsibleContent className="mt-2 flex flex-col gap-3 rounded-md border bg-muted/20 p-3">
                <FieldGroup>
                  <Field>
                    <FieldLabel htmlFor="qa-files">Tệp dự kiến chỉnh sửa</FieldLabel>
                    <Input
                      id="qa-files"
                      value={targetFiles}
                      onChange={(e) => setTargetFiles(e.target.value)}
                      placeholder="Ngăn cách bằng dấu phẩy nếu nhiều tệp"
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="qa-risk">Lưu ý tránh tác dụng phụ</FieldLabel>
                    <Input
                      id="qa-risk"
                      value={riskNote}
                      onChange={(e) => setRiskNote(e.target.value)}
                      placeholder="Ví dụ: Không làm chậm tốc độ phản hồi"
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="qa-reg">Tên bài kiểm tra bổ sung</FieldLabel>
                    <Input id="qa-reg" value={regressionRef} onChange={(e) => setRegressionRef(e.target.value)} placeholder="Tuỳ chọn" />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="qa-trace">Đường dẫn nhật ký đối chiếu</FieldLabel>
                    <Input id="qa-trace" value={traceRef} onChange={(e) => setTraceRef(e.target.value)} placeholder="Tuỳ chọn" />
                  </Field>
                </FieldGroup>
              </CollapsibleContent>
            </Collapsible>

            {ticket.status === "approved" || ticket.status === "applied" || ticket.status === "verified" ? (
              <div className="flex flex-col gap-3 rounded-md border p-3">
                <p className="text-xs font-semibold">Xác nhận sau khi khắc phục</p>
                <FieldGroup>
                  <Field>
                    <FieldLabel htmlFor="qa-gold">Bộ dữ liệu kiểm tra lại</FieldLabel>
                    <Input id="qa-gold" value={goldenSet} onChange={(e) => setGoldenSet(e.target.value)} />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="qa-rollback">Phiên bản dự phòng khi cần hoàn tác</FieldLabel>
                    <Input id="qa-rollback" value={rollbackRef} onChange={(e) => setRollbackRef(e.target.value)} />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="qa-verify">Kết quả chạy thử lại</FieldLabel>
                    <Textarea
                      id="qa-verify"
                      rows={2}
                      value={verifyNote}
                      onChange={(e) => setVerifyNote(e.target.value)}
                      placeholder="Ghi nhận kết quả kiểm tra sau khi sửa..."
                    />
                  </Field>
                </FieldGroup>
              </div>
            ) : null}
          </div>

          <div className="flex flex-col gap-2 border-t pt-3">
            <div className="grid grid-cols-3 gap-2">
              <Button disabled={busy || !rationale.trim()} onClick={() => void submitDecision("approve")}>
                {busy ? <Spinner data-icon="inline-start" /> : <CheckCircle2 data-icon="inline-start" />}
                Duyệt
              </Button>
              <Button variant="secondary" disabled={busy || !rationale.trim()} onClick={() => void submitDecision("request_revision")}>
                <RotateCcw data-icon="inline-start" />
                Sửa lại
              </Button>
              <Button variant="outline" disabled={busy || !rationale.trim()} onClick={() => void submitDecision("reject")}>
                <XCircle data-icon="inline-start" />
                Từ chối
              </Button>
            </div>
            {ticket.status === "approved" || ticket.status === "applied" ? (
              <div className="grid grid-cols-2 gap-2">
                {ticket.status === "approved" ? (
                  <Button variant="outline" disabled={busy || !rationale.trim()} onClick={() => void submitDecision("mark_applied")}>
                    <Wrench data-icon="inline-start" />
                    Đã sửa xong
                  </Button>
                ) : null}
                <Button
                  className={ticket.status === "approved" ? undefined : "col-span-2"}
                  variant="secondary"
                  disabled={busy || !rationale.trim()}
                  onClick={() => void submitDecision("mark_verified")}
                >
                  <ShieldCheck data-icon="inline-start" />
                  Đã kiểm tra lại
                </Button>
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </SheetContent>
  )
}

export function QaTicketsTab({
  tickets,
  summary,
  onReload,
  onNotice,
  onError,
}: {
  tickets: QaTicket[]
  summary: QaTicketSummary
  onReload: () => void
  onNotice: (msg: string) => void
  onError: (msg: string) => void
}) {
  const [q, setQ] = React.useState("")
  const [impact, setImpact] = React.useState("all")
  const [trigger, setTrigger] = React.useState("all")
  const [category, setCategory] = React.useState("all")
  const [status, setStatus] = React.useState("all")
  const [syncing, setSyncing] = React.useState(false)
  const [selectedId, setSelectedId] = React.useState<string | null>(null)

  const selected = React.useMemo(
    () => (selectedId ? tickets.find((t) => t.id === selectedId) ?? null : null),
    [selectedId, tickets],
  )

  const needle = q.trim().toLowerCase()
  const shown = tickets.filter((t) => {
    const effCat = t.confirmed_category ?? t.suggested_category
    if (impact === "heard_wrong" && !t.customer_heard_wrong) return false
    if (impact === "blocked_draft" && t.customer_heard_wrong) return false
    if (trigger !== "all" && t.trigger_source !== trigger) return false
    if (category !== "all" && effCat !== category) return false
    if (status !== "all" && t.status !== status) return false
    if (needle) {
      const toolsStr = t.tool_calls.map((tc) => tc.name).join(" ")
      const hay = `${t.id} ${t.scenario ?? ""} ${t.customer_text} ${t.final_agent_text} ${toolsStr}`.toLowerCase()
      if (!hay.includes(needle)) return false
    }
    return true
  })

  async function handleSync() {
    setSyncing(true)
    try {
      const res = await syncQaTickets()
      onReload()
      onNotice(`Đã cập nhật ${res.synced} phiếu kiểm tra chất lượng mới nhất.`)
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể cập nhật danh sách phiếu.")
    } finally {
      setSyncing(false)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-muted/30 px-3 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          <span>
            Chờ xem xét: <strong className="tabular-nums">{summary.open + summary.triaged}</strong>
          </span>
          <span className="text-destructive">
            Khách đã nghe chưa chuẩn: <strong className="tabular-nums">{summary.heard_wrong}</strong>
          </span>
          <span className="text-amber-700 dark:text-amber-300">
            Chặn kịp từ nháp: <strong className="tabular-nums">{summary.blocked_draft}</strong>
          </span>
          <span>
            Đã xử lý xong: <strong className="tabular-nums">{summary.approved + summary.applied + summary.verified}</strong>
          </span>
        </div>
        <Button size="xs" variant="outline" onClick={() => void handleSync()} disabled={syncing}>
          {syncing ? <Spinner data-icon="inline-start" /> : <RefreshCw data-icon="inline-start" />}
          Cập nhật danh sách
        </Button>
      </div>

      <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-[1.2fr_190px_190px_185px_165px]">
        <InputGroup>
          <InputGroupAddon>
            <Search />
          </InputGroupAddon>
          <InputGroupInput
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm theo câu hỏi, nội dung hoặc kịch bản..."
            aria-label="Tìm phiếu kiểm tra"
          />
        </InputGroup>
        <Select items={IMPACT_FILTER} value={impact} onValueChange={(v) => setImpact(v ?? "all")}>
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc mức tác động">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {Object.entries(IMPACT_FILTER).map(([k, label]) => (
                <SelectItem key={k} value={k}>
                  {label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select items={TRIGGER_FILTER} value={trigger} onValueChange={(v) => setTrigger(v ?? "all")}>
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc nguồn phát hiện">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {Object.entries(TRIGGER_FILTER).map(([k, label]) => (
                <SelectItem key={k} value={k}>
                  {label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select items={CAT_FILTER} value={category} onValueChange={(v) => setCategory(v ?? "all")}>
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc nguyên nhân">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {Object.entries(CAT_FILTER).map(([k, label]) => (
                <SelectItem key={k} value={k}>
                  {label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select items={STATUS_FILTER} value={status} onValueChange={(v) => setStatus(v ?? "all")}>
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc trạng thái">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {Object.entries(STATUS_FILTER).map(([k, label]) => (
                <SelectItem key={k} value={k}>
                  {label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>

      <div className="rounded-lg border">
        <Table className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead className="w-48">Mức ảnh hưởng</TableHead>
              <TableHead className="w-[40%]">Nội dung cuộc hội thoại</TableHead>
              <TableHead className="hidden w-40 lg:table-cell">Nguồn</TableHead>
              <TableHead className="hidden w-40 md:table-cell">Nguyên nhân</TableHead>
              <TableHead className="hidden w-32 sm:table-cell">Trạng thái</TableHead>
              <TableHead className="w-16 text-right">Xem</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((t) => {
              const effCat = t.confirmed_category ?? t.suggested_category
              return (
                <TableRow
                  key={t.id}
                  className="cursor-pointer align-top hover:bg-muted/40"
                  onClick={() => setSelectedId(t.id)}
                >
                  <TableCell className="whitespace-normal">
                    <div className="flex flex-col items-start gap-1">
                      <Badge variant={t.customer_heard_wrong ? "destructive" : "secondary"}>
                        <ShieldAlert className="mr-1 size-3" />
                        {t.customer_heard_wrong ? "Khách đã nghe" : "Chặn kịp ở nháp"}
                      </Badge>
                      <span className="text-[11px] text-muted-foreground">
                        {QA_TRIGGER_LABEL[t.trigger_source] ?? t.trigger_source}
                        {t.repeat_count > 1 ? ` (lặp ${t.repeat_count} lần)` : ""}
                      </span>
                    </div>
                  </TableCell>
                  <TableCell className="max-w-0 whitespace-normal">
                    <div className="line-clamp-2 font-medium" title={t.customer_text}>
                      {t.customer_text || t.final_agent_text || cleanTextForDisplay(t.impact_summary)}
                    </div>
                    <div className="mt-0.5 truncate text-xs text-muted-foreground">
                      {cleanTextForDisplay(t.impact_summary)}
                    </div>
                  </TableCell>
                  <TableCell className="hidden max-w-0 truncate text-xs text-muted-foreground lg:table-cell">
                    {sourceOriginLabel(t.scenario, t.call_name, t.source_kind)}
                    {t.turn !== null ? ` (Lượt ${t.turn})` : ""}
                  </TableCell>
                  <TableCell className="hidden whitespace-normal md:table-cell">
                    <div className="flex flex-col items-start gap-1">
                      <Badge variant={QA_CATEGORY_VARIANT[effCat] ?? "outline"}>
                        {QA_CATEGORY_LABEL[effCat] ?? effCat}
                      </Badge>
                      {!t.confirmed_category ? <span className="text-[10px] text-muted-foreground">Máy gợi ý</span> : null}
                    </div>
                  </TableCell>
                  <TableCell className="hidden whitespace-normal sm:table-cell">
                    <Badge variant={QA_STATUS_VARIANT[t.status] ?? "outline"}>
                      {QA_STATUS_LABEL[t.status] ?? t.status}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      onClick={(e) => {
                        e.stopPropagation()
                        setSelectedId(t.id)
                      }}
                      aria-label="Xem phiếu kiểm tra"
                    >
                      <Eye />
                    </Button>
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
        {shown.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">Không có phiếu nào khớp bộ lọc hiện tại.</p>
        ) : null}
      </div>

      <Sheet open={selected !== null} onOpenChange={(o) => !o && setSelectedId(null)}>
        {selected ? (
          <QaTicketSheet
            key={selected.id}
            ticket={selected}
            onUpdated={onReload}
            onNotice={onNotice}
            onError={onError}
          />
        ) : null}
      </Sheet>
    </div>
  )
}
