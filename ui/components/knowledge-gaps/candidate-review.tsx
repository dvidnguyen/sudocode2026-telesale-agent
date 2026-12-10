"use client"

import * as React from "react"


import { CallContextPane } from "@/components/knowledge-gaps/call-context"
import { KnowledgeIngestProgress } from "@/components/knowledge-gaps/knowledge-ingest-progress"
import { candidateSignal, questionLabel, wasAlsoReportedByStaff, UNCLASSIFIED_TOPIC_LABEL } from "@/components/knowledge-gaps/queue-model"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { ApiError, getC5CandidateContext, listC5KnowledgeChecks, publishC5Candidate, reviewC5Candidate } from "@/lib/api"
import { OUTCOME_LABEL } from "@/lib/format"
import type { C5Candidate, C5CandidateContext, C5Category, C5KnowledgeEntry, C5TopicDefinition } from "@/lib/types"

const REVIEW_OPTIONS: Record<C5Category, string> = {
  knowledge_gap: "Bổ sung tài liệu",
  retrieval: "Lỗi tìm tài liệu",
  tool: "Lỗi công cụ tra cứu",
  handoff: "Chuyển nhân viên chuyên môn",
  unclear: "Không cần bổ sung",
}

const REVIEW_RATIONALE: Record<C5Category, string> = {
  knowledge_gap: "Duyệt tài liệu bổ sung theo nguồn xác nhận đã ghi.",
  retrieval: "Đánh dấu để kiểm tra lại cách tìm tài liệu.",
  tool: "Đánh dấu để kiểm tra lại công cụ tra cứu.",
  handoff: "Đánh dấu để nhân viên chuyên môn xem xét.",
  unclear: "Đánh dấu không cần bổ sung kiến thức.",
}

const MANUFACTURER_TEMPLATE = "Sản phẩm: [điền tên hoặc mã sản phẩm]\nHướng dẫn của hãng: [điền thông tin hãng công bố và phạm vi áp dụng]"
const DOCUMENT_TEMPLATES: Readonly<Partial<Record<string, string>>> = {
  product: "Sản phẩm: [điền tên hoặc mã sản phẩm]\nThông số hoặc công dụng: [điền thông tin đã xác nhận]",
  price: "Mặt hàng hoặc ưu đãi: [điền tên]\nNội dung áp dụng: [điền mức giá hoặc ưu đãi và điều kiện đã xác nhận]",
  policy: "Phạm vi áp dụng: [điền dịch vụ, khu vực hoặc trường hợp]\nQuy định: [điền quy định đã xác nhận]",
  health: MANUFACTURER_TEMPLATE,
}

const DRAFT_SLOT = /\[\s*(?:điền|có\s*\/\s*không)\b/iu

function documentTemplate(candidate: C5Candidate): string {
  if (!candidate.question) return ""
  if (candidate.needs_official_fact) return MANUFACTURER_TEMPLATE
  const question = candidate.question.trim()
  if (candidate.topic === "product") {
    const goods = /^(?:shop|bên em|cửa hàng)(?: mình)? có (?:bán|kinh doanh) (.{1,140}?) không(?: (?:ạ|em))?[?!.]*$/iu.exec(question)
    if (goods) return `Mặt hàng: ${goods[1]}\nDanh mục kinh doanh: [điền có bán hoặc không bán]`
    const use = /^(.{1,140}?) có (?:dùng để|thể) (.{1,100}?)(?: được)? không(?: (?:ạ|em))?[?!.]*$/iu.exec(question)
    if (use) return `Sản phẩm: ${use[1]}\nHạng mục: Sử dụng để ${use[2]}\nThông tin đã xác nhận: [điền hướng dẫn hoặc giới hạn sử dụng của hãng]`
  }
  if (candidate.topic === "policy") {
    const service = /^(?:shop|bên em|cửa hàng)(?: mình)? có (?:cung cấp|nhận|hỗ trợ) (.{1,140}?) không(?: (?:ạ|em))?[?!.]*$/iu.exec(question)
    if (service) return `Dịch vụ: ${service[1]}\nQuy định áp dụng: [điền phạm vi hỗ trợ và điều kiện đã xác nhận]`
  }
  return DOCUMENT_TEMPLATES[candidate.topic ?? ""] ?? "Nội dung bổ sung: [điền dữ kiện hoặc quy định đã xác nhận]"
}

function comparableQuestion(text?: string | null): string {
  return (text ?? "").trim().replace(/[?!.]+$/, "").toLocaleLowerCase("vi")
}

async function findKnowledgeEntry(caseId: string) {
  return (await listC5KnowledgeChecks()).find((entry) => entry.case_id === caseId)
}

export type ReviewDraft = {
  category: C5Category
  answer: string
  source: string
  rationale: string
  officialSource: boolean
}

function initialDraft(candidate: C5Candidate): ReviewDraft {
  const category = candidate.approved ? candidate.category ?? "knowledge_gap" : "knowledge_gap"
  return {
    category,
    answer: candidate.answer?.trim() ? candidate.answer : documentTemplate(candidate),
    source: candidate.source ?? "",
    rationale: candidate.approved ? candidate.rationale ?? "" : "",
    officialSource: false,
  }
}

function CandidateEvidence({ candidate }: { candidate: C5Candidate }) {
  const [result, setResult] = React.useState<{ context: C5CandidateContext | null } | null>(null)

  React.useEffect(() => {
    let cancelled = false
    getC5CandidateContext(candidate.id).then(
      (context) => { if (!cancelled) setResult({ context }) },
      () => { if (!cancelled) setResult({ context: null }) },
    )
    return () => { cancelled = true }
  }, [candidate.id])

  return (
    <div className="space-y-3">
      {candidate.why ? (
        <div className="space-y-1 text-sm text-muted-foreground">
          {candidate.why.miss_label ? (
            <p><span className="font-medium text-foreground">{candidate.why.miss_label}:</span> {candidate.why.next_step}</p>
          ) : null}
          <p>{candidate.why.reason}</p>
          {candidate.why.checked ? <p>Đã đối chiếu {candidate.why.checked}.</p> : null}
          {candidate.why.rule_title ? <p>Quy tắc: {candidate.why.rule_title}</p> : null}
        </div>
      ) : null}
      {candidate.group?.reasons.length ? (
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          {candidate.group.reasons.map((reason) => <li key={reason}>{reason}</li>)}
        </ul>
      ) : null}
      {candidate.group?.members.length ? (
        <div className="text-sm">
          <p className="font-medium">Câu hỏi cùng nội dung</p>
          <ul className="mt-1 list-disc pl-5 text-muted-foreground">
            {candidate.group.members.map((member) => <li key={member.id}>{member.question}</li>)}
          </ul>
        </div>
      ) : null}
      {result && !result.context ? (
        <p className="text-sm text-muted-foreground">Không tải được nội dung cuộc gọi.</p>
      ) : (
        <CallContextPane candidate={candidate} context={result?.context ?? null} loading={!result} />
      )}
    </div>
  )
}

export function CandidateReview({
  candidate,
  topic,
  savedDraft,
  knowledgeEntry,
  onDraftChange,
  onReviewed,
  onPublished,
  readOnly = false,
}: {
  candidate: C5Candidate
  topic?: C5TopicDefinition | null
  savedDraft?: ReviewDraft
  knowledgeEntry?: C5KnowledgeEntry
  onDraftChange?: (draft: ReviewDraft) => void
  onReviewed?: (candidate: C5Candidate) => void
  onPublished?: (caseId: string, entry?: C5KnowledgeEntry) => void
  readOnly?: boolean
}) {
  const [localDraft, setLocalDraft] = React.useState(() => initialDraft(candidate))
  const [evidenceOpen, setEvidenceOpen] = React.useState(false)
  const [confirmationOpen, setConfirmationOpen] = React.useState(false)
  const [busy, setBusy] = React.useState(false)
  const [publishing, setPublishing] = React.useState(false)
  const [storedLocally, setStoredLocally] = React.useState(false)
  const [observedEntry, setObservedEntry] = React.useState<C5KnowledgeEntry>()
  const [error, setError] = React.useState("")
  // The server found a duplicate / conflicting document: the reviewer must say they saw it before adding anyway.
  const [conflict, setConflict] = React.useState("")
  const [conflictSeen, setConflictSeen] = React.useState(false)
  const requestInFlight = React.useRef(false)
  const id = React.useId()
  const draft = savedDraft ?? localDraft
  const indexState = (publishing ? observedEntry ?? knowledgeEntry : knowledgeEntry ?? observedEntry)?.index_state
  const stored = candidate.published || storedLocally || Boolean(observedEntry ?? knowledgeEntry)
  const needsDocument = draft.category === "knowledge_gap"
  const signal = candidateSignal(candidate)
  const statusLine = [
    !topic || signal !== candidate.why?.kind ? signal : null,
    wasAlsoReportedByStaff(candidate) ? "Nhân viên cũng góp ý" : null,
  ].filter(Boolean).join(" · ")
  const documentText = draft.answer.trim()
  const source = draft.source.trim()
  const hasDraftSlot = DRAFT_SLOT.test(documentText)
  const missing = candidate.why?.missing
  const showMissing = missing && comparableQuestion(missing) !== comparableQuestion(candidate.question)
  const canPreview = candidate.reviewable && (!needsDocument || Boolean(candidate.question && documentText && !hasDraftSlot))
  const valid = canPreview && (!needsDocument || Boolean(source && (!candidate.needs_official_fact || draft.officialSource)))

  React.useEffect(() => {
    if (!publishing) return
    let stopped = false
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      const entry = await findKnowledgeEntry(candidate.id).catch(() => undefined)
      if (stopped) return
      if (entry) setObservedEntry(entry)
      timer = setTimeout(() => void poll(), 2400)
    }
    timer = setTimeout(() => void poll(), 1000)
    return () => { stopped = true; clearTimeout(timer) }
  }, [candidate.id, publishing])

  function changeDraft(patch: Partial<ReviewDraft>) {
    const next = { ...draft, ...patch }
    if (patch.answer !== undefined && patch.answer !== draft.answer) setConflict("")  // new text: check again
    setLocalDraft(next)
    onDraftChange?.(next)
  }

  async function saveReview() {
    if (!valid || requestInFlight.current) return
    requestInFlight.current = true
    setBusy(true)
    setError("")
    const body = {
      category: draft.category,
      rationale: draft.rationale.trim() || REVIEW_RATIONALE[draft.category],
      answer: needsDocument ? documentText : undefined,
      source: needsDocument ? source : undefined,
      official_fact: needsDocument && Boolean(candidate.needs_official_fact && draft.officialSource),
      conflicts_ack: needsDocument && Boolean(conflict) && conflictSeen,
    }
    try {
      const review = await reviewC5Candidate(candidate.id, body)
      setConfirmationOpen(false)
      onReviewed?.({
        ...candidate,
        ...review,
        rationale: body.rationale,
        answer: body.answer ?? null,
        source: body.source ?? null,
        reviewable: false,
      })
    } catch (error) {
      if (error instanceof ApiError && error.code === "knowledge_conflict") {
        setConflict(error.message)
        setConflictSeen(false)
      } else {
        setError(error instanceof ApiError ? error.message : "Không thể lưu kết quả duyệt. Hãy thử lại.")
      }
    } finally {
      requestInFlight.current = false
      setBusy(false)
    }
  }

  async function publish() {
    if (requestInFlight.current) return
    requestInFlight.current = true
    setBusy(true)
    setPublishing(true)
    setError("")
    try {
      await publishC5Candidate(candidate.id)
      const entry = await findKnowledgeEntry(candidate.id).catch(() => undefined)
      setStoredLocally(true)
      if (entry) setObservedEntry(entry)
      onPublished?.(candidate.id, entry)
    } catch (error) {
      const entry = await findKnowledgeEntry(candidate.id).catch(() => undefined)
      if (entry) {
        setObservedEntry(entry)
        onPublished?.(candidate.id, entry)
      } else {
        setError(error instanceof ApiError && error.message
          ? error.message : "Chưa xác nhận được tài liệu đã lưu. Hãy tải lại để kiểm tra.")
      }
    } finally {
      requestInFlight.current = false
      setPublishing(false)
      setBusy(false)
    }
  }

  async function checkIndex() {
    if (requestInFlight.current) return
    requestInFlight.current = true
    setBusy(true)
    setError("")
    try {
      const entry = await findKnowledgeEntry(candidate.id)
      if (entry) {
        setObservedEntry(entry)
        onPublished?.(candidate.id, entry)
      } else {
        setError("Chưa tìm thấy tài liệu trong kho.")
      }
    } catch {
      setError("Chưa kiểm tra được trạng thái RAG. Hãy thử lại.")
    } finally {
      requestInFlight.current = false
      setBusy(false)
    }
  }

  return (
    <section className="flex min-w-0 flex-col gap-4 p-4 sm:p-5" aria-labelledby={`${id}-question`}>
      <div className="space-y-1">
        {topic !== undefined ? <Badge variant="outline">{topic?.label ?? UNCLASSIFIED_TOPIC_LABEL}</Badge> : null}
        <h2 id={`${id}-question`} className="text-lg leading-snug font-semibold wrap-anywhere">{questionLabel(candidate)}</h2>
        {candidate.approved ? (
          <p className="text-xs text-muted-foreground">
            {stored ? "Đã lưu tài liệu" : REVIEW_OPTIONS[candidate.category ?? "unclear"]}
            {candidate.reviewer ? ` · Người duyệt: ${candidate.reviewer}` : ""}
          </p>
        ) : statusLine ? <p className="text-xs text-muted-foreground">{statusLine}</p> : null}
        {candidate.call_outcome && (candidate.approved || !signal.startsWith("Kết quả cuộc gọi")) ? (
          <p className="text-xs text-muted-foreground">Kết quả cuộc gọi: {OUTCOME_LABEL[candidate.call_outcome] ?? candidate.call_outcome}</p>
        ) : null}
      </div>

      {showMissing && !candidate.approved ? (
        <p className="text-sm text-muted-foreground">
          <span className="font-medium text-foreground">Cần xác nhận</span> · {missing}
        </p>
      ) : null}
      {candidate.group?.recurrence_of ? (
        <p className="text-sm text-warning">Đã từng bổ sung: {candidate.group.recurrence_of.question}. Kiểm tra tài liệu hiện có trước khi bổ sung.</p>
      ) : null}
      {candidate.queue_exclusion?.reason ? (
        <p className="text-sm text-muted-foreground">{candidate.queue_exclusion.reason}</p>
      ) : null}

      {candidate.approved ? (
        <div className="space-y-3 text-sm">
          {candidate.answer ? <p className="whitespace-pre-wrap wrap-anywhere">{candidate.answer}</p> : null}
          {candidate.source ? <p className="wrap-anywhere text-muted-foreground">Nguồn xác nhận: {candidate.source}</p> : null}
          {candidate.rationale ? <p className="whitespace-pre-wrap wrap-anywhere text-muted-foreground">Kết luận duyệt: {candidate.rationale}</p> : null}
          {candidate.category === "knowledge_gap" ? (
            <>
              <KnowledgeIngestProgress stored={stored} publishing={publishing} indexState={indexState} />
              {!readOnly && (!stored || indexState !== "indexed") ? (
                <Button size="sm" variant={stored ? "outline" : "default"} disabled={busy}
                  onClick={() => void (stored ? checkIndex() : publish())}>
                  {busy ? <Spinner data-icon="inline-start" /> : null}
                  {publishing ? "Đang nạp…" : stored ? "Kiểm tra trạng thái" : "Đưa tài liệu vào kho"}
                </Button>
              ) : null}
            </>
          ) : null}
        </div>
      ) : !readOnly ? (
        <div className="flex flex-col gap-3">
          {!candidate.reviewable ? (
            <p className="text-sm text-muted-foreground">Có thể duyệt sau khi cuộc gọi kết thúc.</p>
          ) : null}
          <div role="group" aria-label="Hướng xử lý" className="flex flex-wrap gap-2 rounded-xl bg-muted/40 p-1.5">
            <Button variant={needsDocument ? "secondary" : "ghost"} aria-pressed={needsDocument}
              disabled={busy || !candidate.question} onClick={() => changeDraft({ category: "knowledge_gap" })}>
              Bổ sung tài liệu
            </Button>
            <Button variant={!needsDocument ? "secondary" : "ghost"} aria-pressed={!needsDocument}
              disabled={busy} onClick={() => changeDraft({ category: "unclear" })}>
              Không cần bổ sung
            </Button>
          </div>
          {needsDocument ? (
            <Field>
              <FieldLabel htmlFor={`${id}-document`}>Nội dung tài liệu bổ sung</FieldLabel>
              <Textarea id={`${id}-document`} rows={4} maxLength={4000} disabled={busy} value={draft.answer}
                aria-describedby={hasDraftSlot ? `${id}-document-hint` : undefined}
                onChange={(event) => changeDraft({ answer: event.target.value })} />
              {hasDraftSlot ? (
                <FieldDescription id={`${id}-document-hint`}>Thay phần trong ngoặc vuông bằng thông tin đã xác nhận.</FieldDescription>
              ) : null}
            </Field>
          ) : (
            <Field>
              <FieldLabel htmlFor={`${id}-reason`}>Lý do không cần bổ sung</FieldLabel>
              <Input id={`${id}-reason`} value={draft.rationale} disabled={busy} maxLength={1000}
                placeholder="Ví dụ: Kho đã có thông tin hoặc câu hỏi ngoài phạm vi"
                onChange={(event) => changeDraft({ rationale: event.target.value })} />
            </Field>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Dialog open={confirmationOpen} onOpenChange={(open) => {
              if (requestInFlight.current) return
              setError("")
              setConfirmationOpen(open)
            }}>
              <DialogTrigger render={<Button disabled={!canPreview || busy} />}>
                {needsDocument ? "Xem trước tài liệu" : "Xem lại quyết định"}
              </DialogTrigger>
              <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-lg" showCloseButton={false}>
                <DialogHeader>
                  <DialogTitle>{needsDocument ? "Xem trước tài liệu bổ sung" : "Xem lại quyết định"}</DialogTitle>
                  <DialogDescription>{questionLabel(candidate)}</DialogDescription>
                </DialogHeader>
                <div className="space-y-3 wrap-anywhere">
                  {needsDocument ? (
                    <>
                      <p className="rounded-lg bg-muted/55 p-3 whitespace-pre-wrap">{documentText}</p>
                      <Field>
                        <FieldLabel htmlFor={`${id}-source`}>Nguồn xác nhận</FieldLabel>
                        <Input id={`${id}-source`} maxLength={500} disabled={busy} value={draft.source}
                          placeholder={candidate.needs_official_fact ? "Tên tài liệu chính thức của hãng" : "Tên tài liệu hoặc người xác nhận"}
                          onChange={(event) => changeDraft({ source: event.target.value })} />
                      </Field>
                      {candidate.needs_official_fact ? (
                        <label className="flex items-start gap-2 text-sm">
                          <input type="checkbox" className="mt-1" checked={draft.officialSource} disabled={busy}
                            onChange={(event) => changeDraft({ officialSource: event.target.checked })} />
                          Nội dung trích từ tài liệu chính thức của hãng.
                        </label>
                      ) : null}
                    </>
                  ) : <p className="font-medium">{REVIEW_OPTIONS[draft.category]}</p>}
                  <details className="text-sm text-muted-foreground">
                    <summary className="w-fit cursor-pointer">Thêm ghi chú</summary>
                    <Input aria-label="Ghi chú duyệt" className="mt-2" maxLength={1000} disabled={busy} value={draft.rationale}
                      onChange={(event) => changeDraft({ rationale: event.target.value })} />
                  </details>
                </div>
                {conflict && needsDocument ? (
                  <div role="alert" className="space-y-2 rounded-lg border border-warning/50 p-3 text-sm">
                    <p className="font-medium">Kiểm tra trùng / mâu thuẫn</p>
                    <p className="wrap-anywhere text-muted-foreground">{conflict}</p>
                    <label className="flex items-start gap-2">
                      <input type="checkbox" className="mt-1" checked={conflictSeen} disabled={busy}
                        onChange={(event) => setConflictSeen(event.target.checked)} />
                      Tôi đã xem tài liệu đang có, vẫn bổ sung nội dung này.
                    </label>
                  </div>
                ) : null}
                {error ? <p role="alert" className="text-destructive">{error}</p> : null}
                <DialogFooter>
                  <DialogClose render={<Button variant="outline" disabled={busy} />}>Quay lại</DialogClose>
                  <Button disabled={busy || !valid || Boolean(conflict && needsDocument && !conflictSeen)} onClick={() => void saveReview()}>
                    {busy ? <Spinner data-icon="inline-start" /> : null}
                    {needsDocument ? "Duyệt tài liệu" : "Lưu quyết định"}
                  </Button>
                </DialogFooter>
              </DialogContent>
            </Dialog>
          </div>
        </div>
      ) : null}
      <details
        className="rounded-lg border px-3 py-2 text-sm"
        onToggle={(event) => { if (event.currentTarget.open) setEvidenceOpen(true) }}
      >
        <summary className="cursor-pointer text-muted-foreground">Bằng chứng và lý do ghi nhận</summary>
        {evidenceOpen ? <div className="mt-3"><CandidateEvidence candidate={candidate} /></div> : null}
      </details>
      {error && !confirmationOpen ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}
    </section>
  )
}
