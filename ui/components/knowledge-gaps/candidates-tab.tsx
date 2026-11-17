"use client"

import * as React from "react"
import { CheckCircle2, Eye, Search, Sparkles } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import { ApiError, publishC5Candidate, reviewC5Candidate } from "@/lib/api"
import { C5_CATEGORY_LABEL, C5_CATEGORY_VARIANT } from "@/lib/format"
import type { C5Candidate, C5Category, C5PublishResult } from "@/lib/types"

const CATEGORIES: C5Category[] = ["knowledge_gap", "retrieval", "tool", "unclear", "handoff"]

const STATUS_FILTER = {
  all: "Mọi trạng thái",
  pending: "Chờ duyệt",
  reviewed: "Đã duyệt (chưa publish)",
  published: "Đã publish RAG",
} as const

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
    <SheetContent className="flex w-full flex-col gap-0 sm:max-w-xl">
      <SheetHeader>
        <SheetTitle className="font-mono text-sm">
          {candidate.id}
        </SheetTitle>
        <SheetDescription>
          {candidate.scenario ? `${candidate.scenario} · ${candidate.call_name ?? "call"}` : `Nguồn: ${candidate.origin}`}
          {candidate.call_status ? ` · ${candidate.call_status}` : ""}
        </SheetDescription>
      </SheetHeader>

      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-auto px-4 pb-4">
        <div className="rounded-lg bg-muted p-3 text-sm">
          <p className="text-xs font-medium text-muted-foreground">Câu hỏi / Tín hiệu cần xem xét</p>
          <p className="mt-1 whitespace-pre-wrap">{candidate.question ?? `(thiếu câu hỏi: ${candidate.question_missing_reason ?? "không có ngữ cảnh khách"})`}</p>
        </div>

        {candidate.occurrences.length > 0 ? (
          <div className="flex flex-col gap-1.5">
            <p className="text-xs font-medium text-muted-foreground">Tín hiệu ghi nhận ({candidate.occurrences.length})</p>
            <div className="flex flex-col gap-1.5">
              {candidate.occurrences.map((o) => (
                <div key={o.source_id} className="rounded-md border px-3 py-2 text-xs">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant="outline" className="font-mono">{o.source_type}</Badge>
                    {o.turn !== null ? <span>lượt {o.turn}</span> : null}
                    <span className="text-muted-foreground">· trạng thái: {o.question_status}</span>
                    {o.answer_turn !== null ? <span className="text-success">· đã trả lời ở lượt {o.answer_turn}</span> : null}
                  </div>
                  {o.evidence ? <p className="mt-1 text-muted-foreground whitespace-pre-wrap">{o.evidence}</p> : null}
                </div>
              ))}
            </div>
          </div>
        ) : null}

        {candidate.approved ? (
          <div className="flex flex-col gap-3 rounded-lg border p-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={C5_CATEGORY_VARIANT[candidate.category ?? "unclear"]}>
                {C5_CATEGORY_LABEL[candidate.category ?? "unclear"]}
              </Badge>
              {candidate.published ? <Badge variant="secondary">Đã publish TEAMGAP-{candidate.id}</Badge> : null}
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
              <FieldDescription>
                Chỉ nhóm &ldquo;Thiếu kiến thức&rdquo; có nguồn BTC chuẩn mới được publish vào RAG; các lỗi retrieval/tool xử lý riêng để không tạo tài liệu trùng.
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="c5-rationale">Lý do & kết luận duyệt</FieldLabel>
              <Textarea
                id="c5-rationale"
                rows={2}
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                placeholder="Đối chiếu nguyên nhân trên catalog / policy BTC…"
              />
            </Field>
            {category === "knowledge_gap" ? (
              <>
                <Field>
                  <FieldLabel htmlFor="c5-answer">Câu trả lời chuẩn (không chứa PII hoặc tiêu đề ##)</FieldLabel>
                  <Textarea
                    id="c5-answer"
                    rows={4}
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
      </div>

      <SheetFooter>
        {!candidate.approved ? (
          <Button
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
          <Button onClick={() => void submitPublish()} disabled={busy}>
            {busy ? <Spinner data-icon="inline-start" /> : <Sparkles data-icon="inline-start" />}
            Publish vào RAG & Tạo Regression
          </Button>
        ) : null}
      </SheetFooter>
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
