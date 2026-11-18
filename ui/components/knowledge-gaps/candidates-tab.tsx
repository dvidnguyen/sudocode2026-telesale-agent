"use client"

import * as React from "react"
import { CheckCircle2, ChevronDown, Code2, ExternalLink, Eye, Search, Sparkles } from "lucide-react"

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
import { ApiError, getC5CandidateContext, publishC5Candidate, reviewC5Candidate } from "@/lib/api"
import {
  C5_CATEGORY_LABEL,
  C5_CATEGORY_VARIANT,
  C5_PRIMARY_CATEGORY_LABEL,
  FEEDBACK_REASON_LABEL,
  OUTCOME_LABEL,
  humanRouteLabel,
  sourceOriginLabel,
} from "@/lib/format"
import type { C5Candidate, C5CandidateContext, C5Category, C5PrimaryCategory, C5PublishResult } from "@/lib/types"

const PRIMARY_CATEGORIES: C5PrimaryCategory[] = ["knowledge_gap", "retrieval", "tool", "unclear"]

const CATEGORY_HINT: Record<C5PrimaryCategory, string> = {
  knowledge_gap:
    "Chọn khi tài liệu hiện tại chưa đủ thông tin (thông số sản phẩm, chính sách, y tế hoặc kênh hỗ trợ trực tiếp).",
  retrieval: "Chọn khi tài liệu đã có sẵn trong kho nhưng trợ lý tìm chưa trúng ở lượt này.",
  tool: "Chọn khi lỗi nằm ở bước tra giá, kiểm kho hoặc gõ sai mã sản phẩm — không đưa giá cố định vào sổ tay.",
  unclear: "Chọn khi câu hỏi chưa rõ ngữ cảnh, khách mặc cả so giá, câu xã giao hoặc trùng chủ đề đã bổ sung.",
}

function toPrimaryCategory(category: C5Category | null): C5PrimaryCategory {
  if (!category || category === "handoff") return "knowledge_gap"
  return category
}

const STATUS_FILTER = {
  all: "Mọi trạng thái",
  pending: "Chờ duyệt",
  reviewed: "Đã duyệt (chưa nạp)",
  published: "Đã đưa vào sổ tay",
} as const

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

function CallContextPane({
  candidate,
  context,
  loading,
}: {
  candidate: C5Candidate
  context: C5CandidateContext | null
  loading: boolean
}) {
  const [showTech, setShowTech] = React.useState(false)
  const highlightSet = React.useMemo(() => new Set(context?.highlight_turns ?? []), [context])

  function scrollToTurn(turnNo: number) {
    const el = document.getElementById(`c5-ctx-turn-${turnNo}`)
    el?.scrollIntoView({ behavior: "smooth", block: "center" })
  }

  const turnsWithTech = React.useMemo(
    () => (context?.turns ?? []).filter((t) => t.tool_calls.length > 0 || t.retrieved_docs.length > 0 || t.guard.length > 0),
    [context],
  )

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-lg bg-muted p-3.5 text-sm">
        <p className="text-xs font-medium text-muted-foreground">Câu hỏi của khách hàng</p>
        <p className="mt-1 whitespace-pre-wrap font-medium">
          {candidate.question ?? `(chưa tách được câu hỏi: ${candidate.question_missing_reason ?? "thiếu ngữ cảnh"})`}
        </p>
      </div>

      <div className="flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-medium text-muted-foreground">
            Nội dung cuộc gọi {context?.turns.length ? `(${context.turns.length} lượt)` : ""}
          </p>
          <div className="flex flex-wrap items-center gap-1.5">
            {context?.outcome ? (
              <Badge variant={context.outcome === "chot_don" ? "secondary" : context.outcome === "tu_choi" ? "destructive" : "outline"}>
                Kết quả: {OUTCOME_LABEL[context.outcome] ?? context.outcome}
              </Badge>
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
            <span className="font-medium text-foreground">Thông tin trước cuộc gọi: </span>
            {context.brief.blockers.map((b) => String(b)).join(", ")}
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
              ? "Cuộc gọi này đã xóa dữ liệu theo yêu cầu riêng tư của khách nên không còn nội dung hiển thị."
              : "Không tìm thấy nhật ký hội thoại chi tiết của cuộc gọi này."}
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
                    {isHit ? <Badge variant="default">Điểm cần xem xét</Badge> : null}
                    {t.route ? <Badge variant="outline">{humanRouteLabel(t.route)}</Badge> : null}
                    {t.feedback ? (
                      <Badge variant={t.feedback.vote === "down" ? "destructive" : "secondary"}>
                        {t.feedback.vote === "down" ? "Cần cải thiện" : "Hài lòng"}
                        {t.feedback.reason ? `: ${FEEDBACK_REASON_LABEL[t.feedback.reason] ?? t.feedback.reason}` : ""}
                      </Badge>
                    ) : null}
                  </div>

                  <div className="space-y-1.5">
                    <p className="whitespace-pre-wrap">
                      <span className="font-semibold text-foreground">Khách hàng: </span>
                      {t.customer_text || <span className="italic text-muted-foreground">(kết thúc cuộc gọi)</span>}
                    </p>
                    <p className="whitespace-pre-wrap text-muted-foreground">
                      <span className="font-semibold text-foreground">Trợ lý: </span>
                      {t.agent_text || <span className="italic">(không có phản hồi)</span>}
                    </p>
                  </div>
                </div>
              )
            })}
          </div>
        ) : null}
      </div>

      {/* Collapsible Technical Evidence Drawer Section */}
      <Collapsible open={showTech} onOpenChange={setShowTech}>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
          <CollapsibleTrigger render={<Button type="button" variant="outline" size="xs" />}>
            <Code2 data-icon="inline-start" />
            {showTech ? "Ẩn chi tiết kỹ thuật" : "Xem chi tiết kỹ thuật"}
            <ChevronDown className={showTech ? "ml-1 size-3.5 rotate-180 transition-transform" : "ml-1 size-3.5 transition-transform"} />
          </CollapsibleTrigger>
          {context?.source_kind === "ui" ? (
            <a href="/trace" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
              Mở Trace UI <ExternalLink className="size-3" />
            </a>
          ) : null}
        </div>

        <CollapsibleContent className="mt-3 flex flex-col gap-3 rounded-lg border bg-muted/30 p-3 text-xs">
          <div className="grid gap-1.5 sm:grid-cols-2">
            <div className="break-all">
              <span className="text-muted-foreground">Mã bản ghi: </span>
              <span className="font-mono">{candidate.id}</span>
            </div>
            <div>
              <span className="text-muted-foreground">Nguồn / Run: </span>
              <span className="font-mono">{candidate.run_id ?? candidate.origin}</span>
            </div>
          </div>

          {candidate.occurrences.length > 0 ? (
            <div className="flex flex-col gap-1.5">
              <p className="font-medium text-muted-foreground">Tín hiệu hệ thống ghi nhận ({candidate.occurrences.length})</p>
              {candidate.occurrences.map((o) => (
                <div key={o.source_id} className="rounded-md border bg-background p-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant="outline" className="font-mono text-[11px]">{o.source_type}</Badge>
                    {o.turn !== null ? <span>Lượt {o.turn}</span> : null}
                    <span className="text-muted-foreground">Trạng thái: {o.question_status}</span>
                    {o.answer_turn !== null ? <span className="text-success">Đã trả lời ở lượt {o.answer_turn}</span> : null}
                  </div>
                  {o.evidence ? <p className="mt-1 whitespace-pre-wrap break-words text-muted-foreground">{o.evidence}</p> : null}
                </div>
              ))}
            </div>
          ) : null}

          {turnsWithTech.length > 0 ? (
            <div className="flex flex-col gap-2">
              <p className="font-medium text-muted-foreground">Công cụ, tài liệu RAG &amp; bộ lọc theo lượt</p>
              {turnsWithTech.map((t) => (
                <div key={t.turn} className="flex flex-col gap-1.5 rounded-md border bg-background p-2.5">
                  <span className="font-semibold">Lượt {t.turn}</span>
                  {t.tool_calls.map((tc, idx) => (
                    <div key={idx} className="flex flex-col gap-0.5 border-l-2 border-muted pl-2 text-[11px]">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge
                          variant="outline"
                          className={
                            tc.status === "error"
                              ? "h-auto max-w-full whitespace-normal break-all border-destructive/50 py-0.5 font-mono text-destructive"
                              : tc.status === "empty"
                                ? "h-auto max-w-full whitespace-normal break-all border-amber-500/50 py-0.5 font-mono text-amber-700 dark:text-amber-300"
                                : "h-auto max-w-full whitespace-normal break-all py-0.5 font-mono"
                          }
                        >
                          {tc.name}
                          {compactArgs(tc.args) ? `(${compactArgs(tc.args)})` : ""}
                        </Badge>
                      </div>
                      <span className="break-words text-muted-foreground">Kết quả: {tc.summary}</span>
                    </div>
                  ))}
                  {t.retrieved_docs.length > 0 ? (
                    <div className="flex flex-wrap items-center gap-1 text-[11px]">
                      <span className="font-medium">Tài liệu kéo lên:</span>
                      {t.retrieved_docs.map((d, idx) => (
                        <Badge key={`${d.chunk_id}-${idx}`} variant="secondary" className="font-mono text-[10px]">
                          {d.chunk_id || d.title || "doc"}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                  {t.guard.length > 0 ? (
                    <div className="flex flex-wrap items-center gap-1 text-[11px]">
                      <span className="font-medium text-destructive">Cảnh báo bộ lọc:</span>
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
              ))}
            </div>
          ) : null}
        </CollapsibleContent>
      </Collapsible>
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
  const [category, setCategory] = React.useState<C5PrimaryCategory>(toPrimaryCategory(candidate.category))
  const [missingMode, setMissingMode] = React.useState<"publishable" | "handoff">(
    candidate.category === "handoff" ? "handoff" : "publishable",
  )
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

  const needsDoc = category === "knowledge_gap" && missingMode === "publishable"

  async function submitReview() {
    if (!rationale.trim()) return
    const backendCategory: C5Category =
      category === "knowledge_gap" && missingMode === "handoff" ? "handoff" : category
    setBusy(true)
    try {
      await reviewC5Candidate(candidate.id, {
        category: backendCategory,
        rationale: rationale.trim(),
        answer: backendCategory === "knowledge_gap" ? answer.trim() : undefined,
        source: backendCategory === "knowledge_gap" ? source.trim() : undefined,
      })
      onReviewed()
      if (backendCategory !== "knowledge_gap") onClose()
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
      onError(e instanceof ApiError ? e.message : "Không thể cập nhật vào sổ tay kiến thức.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <SheetContent className="flex w-full flex-col gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-5xl">
      <SheetHeader className="border-b">
        <SheetTitle className="text-base">Xem xét bổ sung kiến thức</SheetTitle>
        <SheetDescription>
          {sourceOriginLabel(candidate.scenario, candidate.call_name, candidate.origin)}
          {candidate.approved ? " · Đã phân loại" : " · Đang chờ duyệt"}
        </SheetDescription>
      </SheetHeader>

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-auto md:grid-cols-[1.2fr_0.8fr] md:overflow-hidden">
        <div className="border-b p-4 md:min-h-0 md:overflow-auto md:border-r md:border-b-0">
          <CallContextPane candidate={candidate} context={context} loading={ctxLoading} />
        </div>

        <div className="flex flex-col justify-between p-4 md:min-h-0 md:overflow-auto">
          {candidate.approved ? (
            <div className="flex flex-col gap-3 rounded-lg border p-3.5 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={C5_CATEGORY_VARIANT[candidate.category ?? "unclear"]}>
                  {C5_CATEGORY_LABEL[candidate.category ?? "unclear"]}
                </Badge>
                {candidate.category === "handoff" ? <Badge variant="outline">Chuyển nhân viên</Badge> : null}
                {candidate.published ? <Badge variant="secondary">Đã cập nhật vào sổ tay</Badge> : null}
                <span className="text-xs text-muted-foreground">Người duyệt: {candidate.reviewer ?? "Hệ thống"}</span>
              </div>
              <div>
                <p className="text-xs font-medium text-muted-foreground">Kết luận duyệt</p>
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
                  <p className="text-xs font-medium text-muted-foreground">Tài liệu tham chiếu</p>
                  <p className="mt-0.5 break-all text-xs text-muted-foreground">{candidate.source}</p>
                </div>
              ) : null}
            </div>
          ) : (
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="c5-cat">Phân loại nguyên nhân</FieldLabel>
                <Select
                  items={C5_PRIMARY_CATEGORY_LABEL}
                  value={category}
                  onValueChange={(v) => v && setCategory(v as C5PrimaryCategory)}
                >
                  <SelectTrigger id="c5-cat" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {PRIMARY_CATEGORIES.map((c) => (
                        <SelectItem key={c} value={c}>
                          {C5_PRIMARY_CATEGORY_LABEL[c]}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
                <FieldDescription>{CATEGORY_HINT[category]}</FieldDescription>
              </Field>
              {category === "knowledge_gap" ? (
                <Field>
                  <FieldLabel>Cách xử lý thiếu thông tin</FieldLabel>
                  <div className="grid gap-2">
                    <button
                      type="button"
                      aria-pressed={missingMode === "publishable"}
                      onClick={() => setMissingMode("publishable")}
                      className={
                        missingMode === "publishable"
                          ? "rounded-lg border border-primary bg-primary/5 p-2.5 text-left transition-colors"
                          : "rounded-lg border p-2.5 text-left transition-colors hover:bg-muted/40"
                      }
                    >
                      <p className="text-xs font-semibold text-foreground">Bổ sung vào sổ tay (đã có nguồn hãng)</p>
                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                        Viết câu trả lời chuẩn và nguồn đối chiếu để đưa vào kho tìm kiếm cho trợ lý tự trả lời.
                      </p>
                    </button>
                    <button
                      type="button"
                      aria-pressed={missingMode === "handoff"}
                      onClick={() => setMissingMode("handoff")}
                      className={
                        missingMode === "handoff"
                          ? "rounded-lg border border-primary bg-primary/5 p-2.5 text-left transition-colors"
                          : "rounded-lg border p-2.5 text-left transition-colors hover:bg-muted/40"
                      }
                    >
                      <p className="text-xs font-semibold text-foreground">
                        Chưa có nguồn hoặc chuyển nhân viên chuyên môn
                      </p>
                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                        Dùng cho thiếu thông tin y tế, dị ứng hoặc xin số hotline — ghi nhận thiếu nhưng không nạp vào sổ tay.
                      </p>
                    </button>
                  </div>
                </Field>
              ) : null}
              <Field>
                <FieldLabel htmlFor="c5-rationale">Lý do và kết luận</FieldLabel>
                <Textarea
                  id="c5-rationale"
                  rows={3}
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                  placeholder="Nêu rõ lý do phân loại dựa theo cuộc trò chuyện bên trái..."
                />
              </Field>
              {needsDoc ? (
                <>
                  <Field>
                    <FieldLabel htmlFor="c5-answer">Câu trả lời chuẩn bổ sung cho trợ lý</FieldLabel>
                    <Textarea
                      id="c5-answer"
                      rows={5}
                      value={answer}
                      onChange={(e) => setAnswer(e.target.value)}
                      placeholder="Viết câu trả lời chính xác theo tài liệu hãng, không chứa số điện thoại hay địa chỉ khách hàng..."
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="c5-source">Nguồn tài liệu đối chiếu</FieldLabel>
                    <Input
                      id="c5-source"
                      value={source}
                      onChange={(e) => setSource(e.target.value)}
                      placeholder="Ví dụ: Tài liệu thông số gia dụng hoặc chính sách đổi trả của shop"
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
                  (needsDoc && (!answer.trim() || !source.trim()))
                }
              >
                {busy ? <Spinner data-icon="inline-start" /> : <CheckCircle2 data-icon="inline-start" />}
                {candidate.reviewable ? "Lưu kết quả duyệt" : "Cuộc gọi chưa kết thúc"}
              </Button>
            ) : candidate.category === "knowledge_gap" && !candidate.published ? (
              <Button className="w-full" onClick={() => void submitPublish()} disabled={busy}>
                {busy ? <Spinner data-icon="inline-start" /> : <Sparkles data-icon="inline-start" />}
                Cập nhật vào sổ tay &amp; Tạo bài kiểm tra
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
  const [th1View, setTh1View] = React.useState<"all" | "doc" | "handoff">("all")
  const [q, setQ] = React.useState("")
  const [selected, setSelected] = React.useState<C5Candidate | null>(null)

  const counts = React.useMemo(() => {
    let pending = 0
    let doc = 0
    let handoff = 0
    let retrieval = 0
    let tool = 0
    let unclear = 0
    for (const c of candidates) {
      if (!c.approved) {
        pending += 1
        continue
      }
      if (c.category === "knowledge_gap") doc += 1
      else if (c.category === "handoff") handoff += 1
      else if (c.category === "retrieval") retrieval += 1
      else if (c.category === "tool") tool += 1
      else if (c.category === "unclear") unclear += 1
    }
    return { pending, doc, handoff, knowledge_gap: doc + handoff, retrieval, tool, unclear }
  }, [candidates])

  const caseCards: {
    key: "pending" | C5PrimaryCategory
    title: string
    count: number
    subline: string
    rule: string
  }[] = [
    {
      key: "pending",
      title: "Chờ phân loại",
      count: counts.pending,
      subline: "Câu hỏi mới chưa kiểm tra",
      rule: "Các câu hỏi đang chờ duyệt. Bấm vào từng dòng để phân loại vào 1 trong 4 nhóm từ TH1 đến TH4.",
    },
    {
      key: "knowledge_gap",
      title: "TH1: Thiếu thông tin",
      count: counts.knowledge_gap,
      subline: `${counts.doc} sổ tay, ${counts.handoff} chuyển nhân viên`,
      rule: "Tài liệu hiện chưa đủ thông tin. Nếu có nguồn hãng thì bổ sung vào sổ tay; nếu chưa có nguồn hoặc là ca y tế, dị ứng, hotline thì chuyển nhân viên.",
    },
    {
      key: "retrieval",
      title: "TH2: Tìm nhầm tài liệu",
      count: counts.retrieval,
      subline: "Đã có sẵn, cần chỉnh tìm kiếm",
      rule: "Thông tin đã có trong tài liệu gốc nhưng trợ lý tìm chưa trúng ở lượt nói đó. Không viết thêm bài mới để tránh trùng lặp.",
    },
    {
      key: "tool",
      title: "TH3: Lỗi công cụ tra cứu",
      count: counts.tool,
      subline: "Lỗi tra giá, tồn kho, sai mã",
      rule: "Lỗi nằm ở bước tra giá, kiểm kho hoặc gõ sai mã sản phẩm. Không lưu giá hay tồn kho cố định vào sổ tay.",
    },
    {
      key: "unclear",
      title: "TH4: Ngoài phạm vi",
      count: counts.unclear,
      subline: "Mặc cả, hẹn gọi lại, câu trùng",
      rule: "Các câu hỏi mặc cả so giá, hẹn gọi lại hoặc câu trùng lặp chủ đề đã được bổ sung trước đó.",
    },
  ]

  function resetAllFilters() {
    setStatus("all")
    setCategory("all")
    setTh1View("all")
  }

  function toggleCaseCard(key: "pending" | C5PrimaryCategory) {
    const isPendingActive = key === "pending" && status === "pending" && category === "all"
    const isCatActive = key !== "pending" && category === key && status === "all"
    if (isPendingActive || isCatActive) {
      resetAllFilters()
      return
    }
    if (key === "pending") {
      setStatus("pending")
      setCategory("all")
      setTh1View("all")
      return
    }
    setCategory(key)
    setStatus("all")
    setTh1View("all")
  }

  const activeCard = caseCards.find((card) =>
    card.key === "pending" ? status === "pending" && category === "all" : category === card.key,
  )

  const catItems = { all: "Mọi phân loại", ...C5_PRIMARY_CATEGORY_LABEL }
  const needle = q.trim().toLowerCase()
  const shown = candidates.filter((c) => {
    if (status === "pending" && c.approved) return false
    if (status === "reviewed" && (!c.approved || c.published)) return false
    if (status === "published" && !c.published) return false
    if (category !== "all") {
      if (category === "knowledge_gap") {
        if (c.category !== "knowledge_gap" && c.category !== "handoff") return false
        if (th1View === "doc" && c.category !== "knowledge_gap") return false
        if (th1View === "handoff" && c.category !== "handoff") return false
      } else if (c.category !== category) {
        return false
      }
    }
    if (needle && !`${c.id} ${c.question ?? ""} ${c.scenario ?? ""} ${c.rationale ?? ""}`.toLowerCase().includes(needle)) {
      return false
    }
    return true
  })

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-medium text-muted-foreground">Quản lý nhanh theo từng trường hợp</p>
          <Button
            type="button"
            size="xs"
            variant={status === "all" && category === "all" ? "secondary" : "ghost"}
            onClick={resetAllFilters}
          >
            Xem tất cả ({candidates.length})
          </Button>
        </div>

        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {caseCards.map((card) => {
            const isActive =
              card.key === "pending" ? status === "pending" && category === "all" : category === card.key
            const isPendingHighlight = card.key === "pending" && card.count > 0 && !isActive
            return (
              <button
                key={card.key}
                type="button"
                aria-pressed={isActive}
                onClick={() => toggleCaseCard(card.key)}
                className={
                  isActive
                    ? "flex flex-col justify-between gap-1.5 rounded-lg border-2 border-primary bg-primary/5 p-3 text-left transition-colors"
                    : isPendingHighlight
                      ? "flex flex-col justify-between gap-1.5 rounded-lg border border-amber-500/50 bg-amber-500/5 p-3 text-left transition-colors hover:bg-amber-500/10"
                      : "flex flex-col justify-between gap-1.5 rounded-lg border bg-card p-3 text-left transition-colors hover:bg-muted/40"
                }
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-semibold leading-snug text-foreground">{card.title}</span>
                  <span className="text-base leading-none font-semibold tabular-nums text-foreground">{card.count}</span>
                </div>
                <p className="text-[11px] leading-snug text-muted-foreground">{card.subline}</p>
              </button>
            )
          })}
        </div>

        {activeCard ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-muted/30 px-3 py-2 text-xs">
            <div className="min-w-0 flex-1">
              <span className="font-semibold text-foreground">{activeCard.title}: </span>
              <span className="text-muted-foreground">{activeCard.rule}</span>
            </div>
            {category === "knowledge_gap" ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <Button
                  type="button"
                  size="xs"
                  variant={th1View === "all" ? "secondary" : "outline"}
                  onClick={() => setTh1View("all")}
                >
                  Tất cả TH1 ({counts.knowledge_gap})
                </Button>
                <Button
                  type="button"
                  size="xs"
                  variant={th1View === "doc" ? "secondary" : "outline"}
                  onClick={() => setTh1View("doc")}
                >
                  Bổ sung sổ tay ({counts.doc})
                </Button>
                <Button
                  type="button"
                  size="xs"
                  variant={th1View === "handoff" ? "secondary" : "outline"}
                  onClick={() => setTh1View("handoff")}
                >
                  Chuyển nhân viên ({counts.handoff})
                </Button>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>

      <div className="grid gap-2 md:grid-cols-[1fr_200px_210px]">
        <InputGroup>
          <InputGroupAddon>
            <Search />
          </InputGroupAddon>
          <InputGroupInput
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm theo câu hỏi khách hàng hoặc tên kịch bản..."
            aria-label="Tìm câu hỏi"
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
        <Select
          items={catItems}
          value={category}
          onValueChange={(v) => {
            setCategory(v ?? "all")
            setTh1View("all")
          }}
        >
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
              <TableHead className="w-[42%]">Câu hỏi khách hàng</TableHead>
              <TableHead className="hidden w-40 lg:table-cell">Nguồn phát hiện</TableHead>
              <TableHead className="w-48">Phân loại</TableHead>
              <TableHead className="hidden w-40 md:table-cell">Trạng thái</TableHead>
              <TableHead className="w-20 text-right">Xem</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((c) => (
              <TableRow key={c.id} className="cursor-pointer align-top hover:bg-muted/40" onClick={() => setSelected(c)}>
                <TableCell className="max-w-0 whitespace-normal">
                  <div className="line-clamp-2 font-medium" title={c.question ?? ""}>
                    {c.question ?? <span className="italic text-muted-foreground">Chưa trích được câu hỏi khách</span>}
                  </div>
                </TableCell>
                <TableCell className="hidden max-w-0 truncate text-xs text-muted-foreground lg:table-cell">
                  {sourceOriginLabel(c.scenario, c.call_name, c.origin)}
                </TableCell>
                <TableCell className="whitespace-normal">
                  {c.category ? (
                    <Badge variant={C5_CATEGORY_VARIANT[c.category]}>{C5_CATEGORY_LABEL[c.category]}</Badge>
                  ) : (
                    <Badge variant="outline">Chờ phân loại</Badge>
                  )}
                </TableCell>
                <TableCell className="hidden whitespace-normal md:table-cell">
                  {c.published ? (
                    <Badge variant="secondary">Đã đưa vào sổ tay</Badge>
                  ) : c.approved && c.category === "handoff" ? (
                    <Badge variant="outline">Chuyển nhân viên</Badge>
                  ) : c.approved ? (
                    <Badge variant="outline">Đã duyệt</Badge>
                  ) : (
                    <Badge variant="outline">Chờ duyệt</Badge>
                  )}
                </TableCell>
                <TableCell className="text-right">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={(e) => {
                      e.stopPropagation()
                      setSelected(c)
                    }}
                    aria-label="Xem chi tiết câu hỏi"
                  >
                    <Eye />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {shown.length === 0 ? <p className="p-4 text-sm text-muted-foreground">Không có câu hỏi nào khớp bộ lọc hiện tại.</p> : null}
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
