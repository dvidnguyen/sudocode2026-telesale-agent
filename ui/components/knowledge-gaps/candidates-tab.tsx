"use client"

import * as React from "react"
import { CheckCircle2, ExternalLink, Eye, Search, Sparkles } from "lucide-react"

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
import { ApiError, getC5CandidateContext, publishC5Candidate, reviewC5Candidate } from "@/lib/api"
import { C5_CATEGORY_LABEL, C5_CATEGORY_VARIANT, OUTCOME_LABEL } from "@/lib/format"
import type { C5Candidate, C5CandidateContext, C5Category, C5PublishResult } from "@/lib/types"

const CATEGORIES: C5Category[] = ["knowledge_gap", "retrieval", "tool", "unclear", "handoff"]

const CATEGORY_HINT: Record<C5Category, string> = {
  knowledge_gap: "Chỉ chọn & publish khi tài liệu công ty thật sự thiếu và có nguồn BTC gốc hợp lệ (không bịa giá/thông số).",
  retrieval: "Dùng khi tài liệu BTC đã có sẵn nhưng RAG kéo trượt hoặc xếp hạng thấp — sửa retrieval, không tạo doc trùng.",
  tool: "Dùng khi lỗi nằm ở tool tra giá/tồn kho hoặc model truyền sai SKU — sửa tool/prompt, không cứng hóa giá vào KB.",
  unclear: "Dùng khi thiếu bối cảnh từ khách, khách hỏi giá đối thủ (chênh giá bên khác) hoặc nội dung chủ đích không công bố.",
  handoff: "Dùng cho ca y tế/dược sĩ, xin thông tin nội bộ hoặc khách đòi gặp người thật — giữ nguyên ranh giới chuyển người.",
}

const STATUS_FILTER = {
  all: "Mọi trạng thái",
  pending: "Chờ duyệt",
  reviewed: "Đã duyệt (chưa publish)",
  published: "Đã publish RAG",
} as const

function compactArgs(args: Record<string, unknown>): string {
  const entries = Object.entries(args).slice(0, 3)
  if (!entries.length) return ""
  return entries.map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`).join(", ")
}

function CallContextPane({
  candidate,
  context,
  loading,
}: {
  candidate: C5Candidate
  context: C5CandidateContext | null
  loading: boolean
}) {
  const highlightSet = React.useMemo(() => new Set(context?.highlight_turns ?? []), [context])

  function scrollToTurn(turnNo: number) {
    const el = document.getElementById(`c5-ctx-turn-${turnNo}`)
    el?.scrollIntoView({ behavior: "smooth", block: "center" })
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-lg bg-muted p-3 text-sm">
        <p className="text-xs font-medium text-muted-foreground">Câu hỏi / Tín hiệu cần xem xét</p>
        <p className="mt-1 whitespace-pre-wrap font-medium">
          {candidate.question ?? `(thiếu câu hỏi: ${candidate.question_missing_reason ?? "không có ngữ cảnh khách"})`}
        </p>
      </div>

      {candidate.occurrences.length > 0 ? (
        <div className="flex flex-col gap-1.5">
          <p className="text-xs font-medium text-muted-foreground">Tín hiệu hệ thống ghi nhận ({candidate.occurrences.length})</p>
          <div className="flex flex-col gap-1.5">
            {candidate.occurrences.map((o) => (
              <div key={o.source_id} className="rounded-md border px-3 py-2 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant="outline" className="font-mono">{o.source_type}</Badge>
                  {o.turn !== null ? <span>lượt {o.turn}</span> : null}
                  <span className="text-muted-foreground">· trạng thái: {o.question_status}</span>
                  {o.answer_turn !== null ? <span className="text-success">· đã trả lời ở lượt {o.answer_turn}</span> : null}
                </div>
                {o.evidence && !(context?.available && o.turn !== null) ? (
                  <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{o.evidence}</p>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-medium text-muted-foreground">
            Bối cảnh đầy đủ cuộc gọi {context?.turns.length ? `(${context.turns.length} lượt)` : ""}
          </p>
          <div className="flex flex-wrap items-center gap-1.5">
            {context?.outcome ? (
              <Badge variant={context.outcome === "chot_don" ? "secondary" : context.outcome === "tu_choi" ? "destructive" : "outline"}>
                Kết thúc: {OUTCOME_LABEL[context.outcome] ?? context.outcome}
              </Badge>
            ) : null}
            {context?.run_dir ? <Badge variant="outline" className="font-mono text-[11px]">{context.run_dir}</Badge> : null}
            {context?.source_kind === "ui" ? (
              <a href="/trace" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
                Mở Trace UI <ExternalLink className="size-3" />
              </a>
            ) : null}
            {context?.available && context.highlight_turns.length > 0 ? (
              <Button size="xs" variant="outline" onClick={() => scrollToTurn(context.highlight_turns[0])}>
                Tới lượt {context.highlight_turns[0]}
              </Button>
            ) : null}
          </div>
        </div>

        {context?.brief?.blockers && context.brief.blockers.length > 0 ? (
          <div className="rounded-md border bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">Hồ sơ trước cuộc gọi: </span>
            {context.brief.blockers.map((b) => String(b)).join(" · ")}
          </div>
        ) : null}

        {loading ? (
          <div className="flex flex-col gap-2">
            <Skeleton className="h-20" />
            <Skeleton className="h-20" />
          </div>
        ) : context && !context.available ? (
          <p className="rounded-md border border-dashed p-3 text-xs text-muted-foreground">
            {context.reason === "restricted"
              ? "Cuộc gọi này đã được xóa dữ liệu theo yêu cầu riêng tư QT-06; không còn nội dung hội thoại để hiển thị."
              : "Không tìm thấy log hội thoại chi tiết của cuộc gọi này trong eval/runs hoặc phiên UI hiện tại."}
          </p>
        ) : context?.turns.length ? (
          <div className="flex flex-col gap-2">
            {context.turns.map((t) => {
              const isHit = highlightSet.has(t.turn)
              return (
                <div
                  key={t.turn}
                  id={`c5-ctx-turn-${t.turn}`}
                  className={
                    isHit
                      ? "rounded-lg border-2 border-amber-500/60 bg-amber-500/5 p-3 text-xs"
                      : "rounded-lg border p-3 text-xs"
                  }
                >
                  <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold">Lượt {t.turn}</span>
                    {isHit ? <Badge variant="default">Lượt ghi nhận lỗi</Badge> : null}
                    {t.route ? <Badge variant="outline" className="font-mono text-[11px]">{t.route}</Badge> : null}
                    {t.intent && t.intent !== t.route ? (
                      <Badge variant="ghost" className="font-mono text-[11px]">{t.intent}</Badge>
                    ) : null}
                    {t.fallback ? <Badge variant="destructive">fallback: {t.fallback}</Badge> : null}
                    {t.feedback ? (
                      <Badge variant={t.feedback.vote === "down" ? "destructive" : "secondary"}>
                        {t.feedback.vote === "down" ? "👎" : "👍"}
                        {t.feedback.reason ? ` ${t.feedback.reason}` : ""}
                      </Badge>
                    ) : null}
                  </div>

                  <div className="space-y-1.5">
                    <p className="whitespace-pre-wrap">
                      <span className="font-semibold text-foreground">Khách: </span>
                      {t.customer_text || <span className="italic text-muted-foreground">(trống / kết thúc cuộc gọi)</span>}
                    </p>
                    <p className="whitespace-pre-wrap text-muted-foreground">
                      <span className="font-semibold text-foreground">Trợ lý: </span>
                      {t.agent_text || <span className="italic">(không có phản hồi)</span>}
                    </p>
                  </div>

                  {t.tool_calls.length > 0 || t.retrieved_docs.length > 0 || t.guard.length > 0 ? (
                    <div className="mt-2 flex flex-col gap-1 border-t pt-2">
                      {t.tool_calls.map((tc, idx) => (
                        <div key={idx} className="flex flex-wrap items-baseline gap-1.5 text-[11px]">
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
                      {t.retrieved_docs.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-1 text-[11px] text-muted-foreground">
                          <span className="font-medium text-foreground">RAG:</span>
                          {t.retrieved_docs.map((d, idx) => (
                            <Badge key={`${d.chunk_id}-${idx}`} variant="secondary" className="font-mono text-[10px]">
                              {d.chunk_id || d.title || "doc"}
                            </Badge>
                          ))}
                        </div>
                      ) : null}
                      {t.guard.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-1 text-[11px]">
                          <span className="font-medium text-destructive">Guard:</span>
                          {t.guard.flatMap((g, gi) =>
                            g.kinds.map((k) => (
                              <Badge key={`${gi}-${k}`} variant="outline" className="border-destructive/40 text-[10px]">
                                {k} ({g.action})
                              </Badge>
                            )),
                          )}
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              )
            })}
          </div>
        ) : null}
      </div>
    </div>
  )
}

function CandidateSheet({
  candidate,
  onReviewed,
  onPublished,
  onClose,
  onError,
}: {
  candidate: C5Candidate
  onReviewed: () => void
  onPublished: (res: C5PublishResult) => void
  onClose: () => void
  onError: (msg: string) => void
}) {
  const [category, setCategory] = React.useState<C5Category>(candidate.category ?? "knowledge_gap")
  const [rationale, setRationale] = React.useState(candidate.rationale ?? "")
  const [answer, setAnswer] = React.useState(candidate.answer ?? "")
  const [source, setSource] = React.useState(candidate.source ?? "")
  const [busy, setBusy] = React.useState(false)
  const [ctxState, setCtxState] = React.useState<{ id: string; data: C5CandidateContext | null } | null>(null)
  const context = ctxState?.id === candidate.id ? ctxState.data : null
  const ctxLoading = ctxState?.id !== candidate.id

  React.useEffect(() => {
    let cancelled = false
    getC5CandidateContext(candidate.id)
      .then((res) => {
        if (!cancelled) setCtxState({ id: candidate.id, data: res })
      })
      .catch(() => {
        if (!cancelled) setCtxState({ id: candidate.id, data: null })
      })
    return () => {
      cancelled = true
    }
  }, [candidate.id])

  async function submitReview() {
    if (!rationale.trim()) return
    setBusy(true)
    try {
      await reviewC5Candidate(candidate.id, {
        category,
        rationale: rationale.trim(),
        answer: category === "knowledge_gap" ? answer.trim() : undefined,
        source: category === "knowledge_gap" ? source.trim() : undefined,
      })
      onReviewed()
      if (category !== "knowledge_gap") onClose()
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể lưu phân loại.")
    } finally {
      setBusy(false)
    }
  }

  async function submitPublish() {
    setBusy(true)
    try {
      const res = await publishC5Candidate(candidate.id)
      onPublished(res)
      onClose()
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Publish thất bại.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <SheetContent className="flex w-full flex-col gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-5xl">
      <SheetHeader className="border-b">
        <SheetTitle className="font-mono text-sm">
          {candidate.id}
        </SheetTitle>
        <SheetDescription>
          {candidate.scenario ? `${candidate.scenario} · ${candidate.call_name ?? "call"}` : `Nguồn: ${candidate.origin}`}
          {candidate.call_status ? ` · ${candidate.call_status}` : ""}
          {candidate.run_id ? ` · ${candidate.run_id}` : ""}
        </SheetDescription>
      </SheetHeader>

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-auto md:grid-cols-[1.2fr_0.8fr] md:overflow-hidden">
        <div className="border-b p-4 md:min-h-0 md:overflow-auto md:border-r md:border-b-0">
          <CallContextPane candidate={candidate} context={context} loading={ctxLoading} />
        </div>

        <div className="flex flex-col justify-between p-4 md:min-h-0 md:overflow-auto">
          {candidate.approved ? (
            <div className="flex flex-col gap-3 rounded-lg border p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={C5_CATEGORY_VARIANT[candidate.category ?? "unclear"]}>
                  {C5_CATEGORY_LABEL[candidate.category ?? "unclear"]}
                </Badge>
                {candidate.published ? (
                  <Badge variant="secondary" className="max-w-full truncate font-mono" title={`TEAMGAP-${candidate.id}`}>
                    Đã publish TEAMGAP-{candidate.id.slice(0, 12)}…
                  </Badge>
                ) : null}
                <span className="text-xs text-muted-foreground">Duyệt bởi {candidate.reviewer ?? "?"}</span>
              </div>
              <div>
                <p className="text-xs font-medium text-muted-foreground">Lý do phân loại</p>
                <p className="mt-0.5 whitespace-pre-wrap">{candidate.rationale}</p>
              </div>
              {candidate.answer ? (
                <div>
                  <p className="text-xs font-medium text-muted-foreground">Nội dung chuẩn đã duyệt</p>
                  <p className="mt-0.5 whitespace-pre-wrap">{candidate.answer}</p>
                </div>
              ) : null}
              {candidate.source ? (
                <div>
                  <p className="text-xs font-medium text-muted-foreground">Nguồn BTC</p>
                  <p className="mt-0.5 text-xs text-muted-foreground">{candidate.source}</p>
                </div>
              ) : null}
            </div>
          ) : (
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="c5-cat">Phân loại</FieldLabel>
                <Select
                  items={C5_CATEGORY_LABEL}
                  value={category}
                  onValueChange={(v) => v && setCategory(v as C5Category)}
                >
                  <SelectTrigger id="c5-cat" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {CATEGORIES.map((c) => (
                        <SelectItem key={c} value={c}>
                          {C5_CATEGORY_LABEL[c]}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
                <FieldDescription>{CATEGORY_HINT[category]}</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="c5-rationale">Lý do & kết luận duyệt</FieldLabel>
                <Textarea
                  id="c5-rationale"
                  rows={3}
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                  placeholder="Ghi rõ lỗi ở đâu (thiếu trong KB, RAG kéo hụt, tool sai SKU, hay khách hỏi ngoài phạm vi)…"
                />
              </Field>
              {category === "knowledge_gap" ? (
                <>
                  <Field>
                    <FieldLabel htmlFor="c5-answer">Câu trả lời chuẩn (không chứa PII hoặc tiêu đề ##)</FieldLabel>
                    <Textarea
                      id="c5-answer"
                      rows={5}
                      value={answer}
                      onChange={(e) => setAnswer(e.target.value)}
                      placeholder="Viết đúng theo catalog/policy BTC, nêu rõ phạm vi nếu catalog chưa có…"
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="c5-source">Nguồn BTC tham chiếu</FieldLabel>
                    <Input
                      id="c5-source"
                      value={source}
                      onChange={(e) => setSource(e.target.value)}
                      placeholder="vd: BTC-Data-Vong1-TEAMS/catalog/products.json (SKU-…)"
                    />
                  </Field>
                </>
              ) : null}
            </FieldGroup>
          )}

          <div className="mt-4 flex justify-end border-t pt-3">
            {!candidate.approved ? (
              <Button
                className="w-full"
                onClick={() => void submitReview()}
                disabled={
                  busy ||
                  !candidate.reviewable ||
                  !rationale.trim() ||
                  (category === "knowledge_gap" && (!answer.trim() || !source.trim()))
                }
              >
                {busy ? <Spinner data-icon="inline-start" /> : <CheckCircle2 data-icon="inline-start" />}
                {candidate.reviewable ? "Lưu duyệt candidate" : "Cuộc gọi chưa hoàn tất"}
              </Button>
            ) : candidate.category === "knowledge_gap" && !candidate.published ? (
              <Button className="w-full" onClick={() => void submitPublish()} disabled={busy}>
                {busy ? <Spinner data-icon="inline-start" /> : <Sparkles data-icon="inline-start" />}
                Publish vào RAG & Tạo Regression
              </Button>
            ) : null}
          </div>
        </div>
      </div>
    </SheetContent>
  )
}

export function CandidatesTab({
  candidates,
  onReload,
  onPublished,
  onError,
}: {
  candidates: C5Candidate[]
  onReload: () => void
  onPublished: (res: C5PublishResult) => void
  onError: (msg: string) => void
}) {
  const [status, setStatus] = React.useState("all")
  const [category, setCategory] = React.useState("all")
  const [q, setQ] = React.useState("")
  const [selected, setSelected] = React.useState<C5Candidate | null>(null)

  const catItems = { all: "Mọi phân loại", ...C5_CATEGORY_LABEL }
  const needle = q.trim().toLowerCase()
  const shown = candidates.filter((c) => {
    if (status === "pending" && c.approved) return false
    if (status === "reviewed" && (!c.approved || c.published)) return false
    if (status === "published" && !c.published) return false
    if (category !== "all" && c.category !== category) return false
    if (needle && !`${c.id} ${c.question ?? ""} ${c.scenario ?? ""} ${c.rationale ?? ""}`.toLowerCase().includes(needle)) {
      return false
    }
    return true
  })

  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-2 md:grid-cols-[1fr_200px_190px]">
        <InputGroup>
          <InputGroupAddon>
            <Search />
          </InputGroupAddon>
          <InputGroupInput
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm theo mã candidate, câu hỏi, kịch bản…"
            aria-label="Tìm candidate"
          />
        </InputGroup>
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
        <Select items={catItems} value={category} onValueChange={(v) => setCategory(v ?? "all")}>
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc phân loại">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {Object.entries(catItems).map(([k, label]) => (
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
              <TableHead className="w-32">Mã</TableHead>
              <TableHead className="w-[40%]">Câu hỏi / Tín hiệu</TableHead>
              <TableHead className="hidden w-36 lg:table-cell">Nguồn · Cuộc</TableHead>
              <TableHead className="w-36">Phân loại</TableHead>
              <TableHead className="hidden w-36 md:table-cell">Trạng thái</TableHead>
              <TableHead className="w-12" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((c) => (
              <TableRow key={c.id} className="align-top">
                <TableCell className="font-mono text-xs">{c.id.slice(0, 12)}…</TableCell>
                <TableCell className="max-w-0 whitespace-normal">
                  <div className="line-clamp-2 font-medium" title={c.question ?? ""}>
                    {c.question ?? <span className="text-muted-foreground italic">Thiếu câu hỏi khách ({c.question_missing_reason ?? "empty"})</span>}
                  </div>
                  {c.rationale ? (
                    <div className="mt-0.5 truncate text-xs text-muted-foreground" title={c.rationale}>
                      {c.rationale}
                    </div>
                  ) : null}
                </TableCell>
                <TableCell className="hidden max-w-0 truncate text-xs text-muted-foreground lg:table-cell">
                  {c.scenario ? `${c.scenario} · ${c.call_name ?? ""}` : c.origin}
                </TableCell>
                <TableCell className="whitespace-normal">
                  {c.category ? (
                    <Badge variant={C5_CATEGORY_VARIANT[c.category]}>{C5_CATEGORY_LABEL[c.category]}</Badge>
                  ) : (
                    <Badge variant="outline">Chưa phân loại</Badge>
                  )}
                </TableCell>
                <TableCell className="hidden whitespace-normal md:table-cell">
                  {c.published ? (
                    <Badge variant="secondary">Đã publish RAG</Badge>
                  ) : c.approved ? (
                    <Badge variant="outline">Đã duyệt</Badge>
                  ) : (
                    <Badge variant="outline">Chờ duyệt</Badge>
                  )}
                </TableCell>
                <TableCell>
                  <Button variant="ghost" size="icon-sm" onClick={() => setSelected(c)} aria-label={`Xem ${c.id}`}>
                    <Eye />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {shown.length === 0 ? <p className="p-4 text-sm text-muted-foreground">Không có candidate nào khớp bộ lọc.</p> : null}
      </div>

      <Sheet open={selected !== null} onOpenChange={(o) => !o && setSelected(null)}>
        {selected ? (
          <CandidateSheet
            key={selected.id}
            candidate={selected}
            onReviewed={onReload}
            onPublished={onPublished}
            onClose={() => setSelected(null)}
            onError={onError}
          />
        ) : null}
      </Sheet>
    </div>
  )
}
