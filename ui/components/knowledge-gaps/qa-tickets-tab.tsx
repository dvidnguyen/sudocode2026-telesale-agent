"use client"

import * as React from "react"
import { CheckCircle2, Eye, RefreshCw, RotateCcw, Search, ShieldAlert, ShieldCheck, Wrench, XCircle } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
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
  all: "Mọi tác động",
  heard_wrong: "Khách ĐÃ nghe sai",
  blocked_draft: "Guard chặn ở nháp",
} as const

const TRIGGER_FILTER = { all: "Mọi nguồn bắt", ...QA_TRIGGER_LABEL } as const
const CAT_FILTER = { all: "Mọi phân loại", ...QA_CATEGORY_LABEL } as const
const STATUS_FILTER = { all: "Mọi trạng thái", ...QA_STATUS_LABEL } as const

function compactArgs(args: Record<string, unknown>): string {
  const entries = Object.entries(args).slice(0, 3)
  if (!entries.length) return ""
  return entries.map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`).join(", ")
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
  const [goldenSet, setGoldenSet] = React.useState(ticket.verified_golden_set ?? "eval/testsets/dev")
  const [rollbackRef, setRollbackRef] = React.useState(ticket.rollback_ref ?? ticket.git_revision ?? "")
  const [verifyNote, setVerifyNote] = React.useState(ticket.verification_note ?? "")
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
          ? `Đã cập nhật ticket ${updated.id} (${QA_STATUS_LABEL[updated.status]}) và đẩy candidate ${updated.linked_gap_id} sang tab Lỗ hổng kiến thức M1.`
          : `Đã cập nhật ticket ${updated.id} → ${QA_STATUS_LABEL[updated.status] ?? updated.status}.`,
      )
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể lưu quyết định ticket QA.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <SheetContent className="flex w-full flex-col gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-5xl">
      <SheetHeader className="border-b">
        <div className="flex flex-wrap items-center gap-2 pr-8">
          <SheetTitle className="font-mono text-sm">{ticket.id}</SheetTitle>
          <Badge variant={QA_STATUS_VARIANT[ticket.status] ?? "outline"}>{QA_STATUS_LABEL[ticket.status] ?? ticket.status}</Badge>
          <Badge variant={ticket.customer_heard_wrong ? "destructive" : "secondary"}>
            {ticket.customer_heard_wrong ? "Khách ĐÃ nghe sai / lỗi" : "Guard chặn kịp ở nháp"}
          </Badge>
          {ticket.repeat_count > 1 ? <Badge variant="outline">Lặp {ticket.repeat_count} lần</Badge> : null}
        </div>
        <SheetDescription>
          {ticket.scenario ?? ticket.source_kind}
          {ticket.call_name ? ` · ${ticket.call_name}` : ""}
          {ticket.turn !== null ? ` · lượt ${ticket.turn}` : ""}
          {ticket.run_id ? ` · ${ticket.run_id}` : ""}
        </SheetDescription>
      </SheetHeader>

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-auto md:grid-cols-[1.2fr_0.8fr] md:overflow-hidden">
        <div className="flex flex-col gap-4 border-b p-4 md:min-h-0 md:overflow-auto md:border-r md:border-b-0">
          {/* Impact & Machine Suggested Diagnosis */}
          <div
            className={
              ticket.customer_heard_wrong
                ? "rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-xs"
                : "rounded-lg border border-amber-500/40 bg-amber-500/5 p-3 text-xs"
            }
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-foreground">{ticket.impact_summary}</span>
              <Badge variant={QA_CATEGORY_VARIANT[ticket.suggested_category] ?? "outline"}>
                Đề xuất: {QA_CATEGORY_LABEL[ticket.suggested_category] ?? ticket.suggested_category}
              </Badge>
            </div>
            {ticket.diagnosis_note ? <p className="mt-1.5 text-muted-foreground">{ticket.diagnosis_note}</p> : null}
            {ticket.proposed_fix_note ? <p className="mt-1 text-muted-foreground">Gợi ý sửa: {ticket.proposed_fix_note}</p> : null}
          </div>

          {/* 3-Layer Speech Evidence (masked PII) */}
          <div className="flex flex-col gap-2">
            <p className="text-xs font-medium text-muted-foreground">Bằng chứng tại lượt xảy ra (đã che PII)</p>
            <div className="rounded-md bg-muted p-3 text-xs">
              <span className="font-semibold text-foreground">Khách hỏi: </span>
              <span className="whitespace-pre-wrap">{ticket.customer_text || "(trống / lượt kết thúc)"}</span>
            </div>
            {ticket.draft_agent_text ? (
              <div className="rounded-md border border-amber-500/50 bg-amber-500/5 p-3 text-xs">
                <p className="mb-1 font-semibold text-amber-700 dark:text-amber-300">Agent ĐỊNH nói (bản nháp bị Guard chặn):</p>
                <p className="whitespace-pre-wrap">{ticket.draft_agent_text}</p>
              </div>
            ) : null}
            <div className="rounded-md border p-3 text-xs">
              <span className="font-semibold text-foreground">Khách THỰC SỰ nghe: </span>
              <span className="whitespace-pre-wrap text-muted-foreground">{ticket.final_agent_text || "(không có phản hồi)"}</span>
            </div>
          </div>

          {/* Tool calls, Docs & Guard/Jev */}
          {ticket.tool_calls.length > 0 || ticket.guard_notes.length > 0 || ticket.retrieved_docs.length > 0 ? (
            <div className="flex flex-col gap-2">
              <p className="text-xs font-medium text-muted-foreground">Tool calls, RAG &amp; Guard / Jev</p>
              <div className="flex flex-col gap-1.5 rounded-md border p-3 text-xs">
                {ticket.tool_calls.map((tc, i) => (
                  <div key={i} className="flex flex-wrap items-baseline gap-1.5">
                    <Badge
                      variant="outline"
                      className={
                        tc.status === "error"
                          ? "border-destructive/50 font-mono text-destructive"
                          : tc.status === "empty"
                            ? "border-amber-500/50 font-mono text-amber-700 dark:text-amber-300"
                            : "font-mono"
                      }
                    >
                      {tc.name}
                      {compactArgs(tc.args) ? `(${compactArgs(tc.args)})` : ""}
                    </Badge>
                    <span className="text-muted-foreground">→ {tc.summary}</span>
                  </div>
                ))}
                {ticket.retrieved_docs.length > 0 ? (
                  <div className="flex flex-wrap items-center gap-1 pt-1">
                    <span className="font-medium">RAG:</span>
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
            </div>
          ) : null}

          {/* Traceability Metadata */}
          <div className="grid gap-2 rounded-md border bg-muted/30 p-3 text-xs sm:grid-cols-2">
            <div>
              <span className="text-muted-foreground">Nguồn bắt: </span>
              <span className="font-medium">{QA_TRIGGER_LABEL[ticket.trigger_source] ?? ticket.trigger_source}</span>
            </div>
            <div>
              <span className="text-muted-foreground">Git / Catalog: </span>
              <span className="font-mono">
                {ticket.git_revision ?? "–"} · {ticket.catalog_version ?? "–"}
              </span>
            </div>
            <div>
              <span className="text-muted-foreground">Playbook / Run: </span>
              <span className="font-mono">
                {ticket.playbook_version ?? "–"} · {ticket.run_dir ?? ticket.run_id ?? "–"}
              </span>
            </div>
            <div className="truncate">
              <span className="text-muted-foreground">Trace: </span>
              {ticket.trace_ref?.startsWith("http") || ticket.trace_ref?.startsWith("/") ? (
                <a href={ticket.trace_ref} target="_blank" rel="noreferrer" className="font-mono text-primary hover:underline">
                  {ticket.trace_ref}
                </a>
              ) : (
                <span className="font-mono">{ticket.trace_ref ?? "–"}</span>
              )}
            </div>
            {ticket.linked_gap_id ? (
              <div className="sm:col-span-2">
                <span className="text-muted-foreground">Đã liên kết Knowledge Gap M1: </span>
                <span className="font-mono font-medium">{ticket.linked_gap_id}</span>
              </div>
            ) : null}
          </div>

          {/* Full Conversation Context */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-muted-foreground">Ngữ cảnh các lượt trong cuộc gọi</p>
              {context?.outcome ? (
                <Badge variant="outline">Kết thúc: {OUTCOME_LABEL[context.outcome] ?? context.outcome}</Badge>
              ) : null}
            </div>
            {ctxLoading ? (
              <Skeleton className="h-20" />
            ) : !context?.available ? (
              <p className="rounded-md border border-dashed p-3 text-xs text-muted-foreground">
                {context?.reason === "restricted"
                  ? "Cuộc gọi đã bị xóa dữ liệu theo QT-06; không còn hội thoại chi tiết."
                  : "Không tìm thấy full transcript ngoài bằng chứng lượt trên."}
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
                        {isHit ? <Badge variant="default">Lượt của ticket</Badge> : null}
                        {t.fallback ? <Badge variant="destructive">fallback: {t.fallback}</Badge> : null}
                      </div>
                      <p className="whitespace-pre-wrap">
                        <span className="font-medium">Khách: </span>
                        {t.customer_text || <span className="italic text-muted-foreground">(trống)</span>}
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
        </div>

        {/* Right Pane: Reviewer Triage & Verification */}
        <div className="flex flex-col justify-between gap-4 p-4 md:min-h-0 md:overflow-auto">
          <div className="flex flex-col gap-4">
            <div className="rounded-md border bg-muted/40 p-3 text-xs text-muted-foreground">
              <p className="font-semibold text-foreground">Hướng dẫn người duyệt ra quyết định</p>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                <li><strong>Duyệt:</strong> Bằng chứng chỉ rõ nguyên nhân, sửa đúng tầng, không đụng gói BTC.</li>
                <li><strong>Sửa lại:</strong> Nguyên nhân đúng nhưng chọn sai tầng sửa (vd. đổi từ code sang mô tả tool/prompt).</li>
                <li><strong>Từ chối:</strong> Guard/Agent chạy đúng thiết kế (<code>guard_ok</code>), nhãn sai, hoặc đòi sửa dữ liệu BTC.</li>
              </ul>
            </div>

            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="qa-cat">Phân loại nguyên nhân</FieldLabel>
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
                <FieldLabel htmlFor="qa-layer">Tầng đề xuất sửa</FieldLabel>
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
                <FieldDescription>Chọn tầng sửa đúng gốc rễ, tránh vá cứng bằng code cho lỗi tool/RAG.</FieldDescription>
              </Field>

              {category === "knowledge_gap" && !ticket.linked_gap_id ? (
                <label className="flex cursor-pointer items-center gap-2 rounded-md border p-2.5 text-xs">
                  <input
                    type="checkbox"
                    className="size-4 accent-primary"
                    checked={pushToM1}
                    onChange={(e) => setPushToM1(e.target.checked)}
                  />
                  <span>Khi bấm Duyệt, đẩy luôn sang tab Lỗ hổng kiến thức M1 để biên soạn RAG</span>
                </label>
              ) : null}

              <Field>
                <FieldLabel htmlFor="qa-files">File dự kiến sửa (cách nhau dấu phẩy)</FieldLabel>
                <Input
                  id="qa-files"
                  value={targetFiles}
                  onChange={(e) => setTargetFiles(e.target.value)}
                  placeholder="vd: core/mcp/servers.py, core/loop/prompts.py"
                />
              </Field>

              <Field>
                <FieldLabel htmlFor="qa-risk">Rủi ro &amp; tác dụng phụ cần tránh</FieldLabel>
                <Input
                  id="qa-risk"
                  value={riskNote}
                  onChange={(e) => setRiskNote(e.target.value)}
                  placeholder="vd: Không làm chậm TTFT hoặc chặn nhầm SKU hợp lệ"
                />
              </Field>

              <Field>
                <FieldLabel htmlFor="qa-reg">Mã test hồi quy sẽ thêm</FieldLabel>
                <Input
                  id="qa-reg"
                  value={regressionRef}
                  onChange={(e) => setRegressionRef(e.target.value)}
                  placeholder="vd: tests/test_app.py::test_j069_4_items"
                />
              </Field>

              <Field>
                <FieldLabel htmlFor="qa-trace">Link trace LangSmith / Log</FieldLabel>
                <Input
                  id="qa-trace"
                  value={traceRef}
                  onChange={(e) => setTraceRef(e.target.value)}
                  placeholder="https://smith.langchain.com/... hoặc eval/runs/..."
                />
              </Field>

              <Field>
                <FieldLabel htmlFor="qa-rationale">Lý do quyết định của người duyệt</FieldLabel>
                <Textarea
                  id="qa-rationale"
                  rows={3}
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                  placeholder="Ghi rõ vì sao duyệt, yêu cầu sửa tầng nào, hoặc vì sao từ chối..."
                />
              </Field>
            </FieldGroup>

            {ticket.status === "approved" || ticket.status === "applied" || ticket.status === "verified" ? (
              <div className="flex flex-col gap-3 rounded-md border p-3">
                <p className="text-xs font-semibold">Kiểm chứng trước/sau &amp; Rollback</p>
                <FieldGroup>
                  <Field>
                    <FieldLabel htmlFor="qa-gold">Golden set kiểm chứng</FieldLabel>
                    <Input id="qa-gold" value={goldenSet} onChange={(e) => setGoldenSet(e.target.value)} />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="qa-rollback">Phiên bản quay lui (Rollback)</FieldLabel>
                    <Input id="qa-rollback" value={rollbackRef} onChange={(e) => setRollbackRef(e.target.value)} />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="qa-verify">Kết quả chạy trước/sau</FieldLabel>
                    <Textarea
                      id="qa-verify"
                      rows={2}
                      value={verifyNote}
                      onChange={(e) => setVerifyNote(e.target.value)}
                      placeholder="vd: Pass regression J069; TSR/HR trên testset không tụt"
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
                    Đã áp dụng sửa
                  </Button>
                ) : null}
                <Button
                  className={ticket.status === "approved" ? undefined : "col-span-2"}
                  variant="secondary"
                  disabled={busy || !rationale.trim()}
                  onClick={() => void submitDecision("mark_verified")}
                >
                  <ShieldCheck data-icon="inline-start" />
                  Xác nhận đã kiểm chứng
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
      onNotice(`Đã đồng bộ ${res.synced} tín hiệu Guard / Tool từ UI và ${res.runs_scanned.join(", ") || "chưa có run dev"}.`)
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể đồng bộ ticket QA.")
    } finally {
      setSyncing(false)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-muted/30 px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <span>
            Chờ xử lý: <strong className="tabular-nums">{summary.open + summary.triaged}</strong>
          </span>
          <span className="text-destructive">
            Khách nghe sai: <strong className="tabular-nums">{summary.heard_wrong}</strong>
          </span>
          <span className="text-amber-700 dark:text-amber-300">
            Guard chặn nháp: <strong className="tabular-nums">{summary.blocked_draft}</strong>
          </span>
          <span>
            Đã duyệt / Kiểm chứng: <strong className="tabular-nums">{summary.approved + summary.applied + summary.verified}</strong>
          </span>
        </div>
        <Button size="xs" variant="outline" onClick={() => void handleSync()} disabled={syncing}>
          {syncing ? <Spinner data-icon="inline-start" /> : <RefreshCw data-icon="inline-start" />}
          Quét lại dev &amp; UI
        </Button>
      </div>

      <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-[1.2fr_170px_180px_190px_165px]">
        <InputGroup>
          <InputGroupAddon>
            <Search />
          </InputGroupAddon>
          <InputGroupInput
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm mã ticket, kịch bản, tool, nội dung…"
            aria-label="Tìm ticket QA"
          />
        </InputGroup>
        <Select items={IMPACT_FILTER} value={impact} onValueChange={(v) => setImpact(v ?? "all")}>
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc tác động">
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
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc nguồn bắt">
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
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc phân loại">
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
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc vòng đời">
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
              <TableHead className="w-36">Mã · Kịch bản</TableHead>
              <TableHead className="w-44">Tác động · Nguồn</TableHead>
              <TableHead className="w-[36%]">Khách hỏi · Bằng chứng</TableHead>
              <TableHead className="hidden w-40 md:table-cell">Phân loại</TableHead>
              <TableHead className="hidden w-32 sm:table-cell">Vòng đời</TableHead>
              <TableHead className="w-12" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((t) => {
              const effCat = t.confirmed_category ?? t.suggested_category
              return (
                <TableRow key={t.id} className="align-top">
                  <TableCell className="max-w-0 truncate text-xs">
                    <div className="font-mono font-medium">{t.id.slice(0, 12)}…</div>
                    <div className="truncate text-muted-foreground">
                      {t.scenario ?? t.source_kind}
                      {t.turn !== null ? ` · T${t.turn}` : ""}
                    </div>
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    <div className="flex flex-col items-start gap-1">
                      <Badge variant={t.customer_heard_wrong ? "destructive" : "secondary"}>
                        <ShieldAlert className="mr-1 size-3" />
                        {t.customer_heard_wrong ? "Khách nghe sai" : "Chặn ở nháp"}
                      </Badge>
                      <span className="text-[11px] text-muted-foreground">
                        {QA_TRIGGER_LABEL[t.trigger_source] ?? t.trigger_source}
                        {t.repeat_count > 1 ? ` · ×${t.repeat_count}` : ""}
                      </span>
                    </div>
                  </TableCell>
                  <TableCell className="max-w-0 whitespace-normal">
                    <div className="line-clamp-2 font-medium" title={t.customer_text}>
                      {t.customer_text || t.final_agent_text || t.impact_summary}
                    </div>
                    <div className="mt-0.5 truncate text-xs text-muted-foreground" title={t.impact_summary}>
                      {t.tool_calls.length > 0 ? `[${t.tool_calls.map((tc) => tc.name).join(", ")}] ` : ""}
                      {t.impact_summary}
                    </div>
                  </TableCell>
                  <TableCell className="hidden whitespace-normal md:table-cell">
                    <div className="flex flex-col items-start gap-1">
                      <Badge variant={QA_CATEGORY_VARIANT[effCat] ?? "outline"}>
                        {QA_CATEGORY_LABEL[effCat] ?? effCat}
                      </Badge>
                      {!t.confirmed_category ? (
                        <span className="text-[10px] text-muted-foreground">đề xuất</span>
                      ) : null}
                    </div>
                  </TableCell>
                  <TableCell className="hidden whitespace-normal sm:table-cell">
                    <Badge variant={QA_STATUS_VARIANT[t.status] ?? "outline"}>
                      {QA_STATUS_LABEL[t.status] ?? t.status}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <Button variant="ghost" size="icon-sm" onClick={() => setSelectedId(t.id)} aria-label={`Xem ${t.id}`}>
                      <Eye />
                    </Button>
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
        {shown.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">Không có ticket QA nào khớp bộ lọc (hoặc chưa chạy lượt dev/UI có sự cố).</p>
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
