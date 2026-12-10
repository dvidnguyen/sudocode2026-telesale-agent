"use client"

import * as React from "react"
import { ChevronDown } from "lucide-react"

import { CandidateReview } from "@/components/knowledge-gaps/candidate-review"
import { INDEX_STATUS } from "@/components/knowledge-gaps/knowledge-ingest-progress"
import { isAgentIssue, questionLabel, testStatus } from "@/components/knowledge-gaps/queue-model"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ApiError, getC5KnowledgeComparison, testC5Knowledge } from "@/lib/api"
import { cn } from "@/lib/utils"
import type { C5Candidate, C5KnowledgeCheck, C5KnowledgeComparison, C5KnowledgeEntry, C5RegressionCase } from "@/lib/types"

function KnowledgeResult({
  entry,
  onChecked,
}: {
  entry: C5KnowledgeEntry
  onChecked: (caseId: string, check: C5KnowledgeCheck) => void
}) {
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState("")
  const [preview, setPreview] = React.useState<C5KnowledgeComparison | null>(null)
  const [selectedTurn, setSelectedTurn] = React.useState<number>()
  const [loading, setLoading] = React.useState(true)

  React.useEffect(() => {
    let cancelled = false
    getC5KnowledgeComparison(entry.case_id, selectedTurn).then((value) => {
      if (!cancelled) setPreview(value)
    }).catch((error) => {
      if (!cancelled) setError(error instanceof ApiError ? error.message : "Không tải được lượt hội thoại gốc.")
    }).finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [entry.case_id, selectedTurn])

  const replay = preview?.replay
  const before = replay?.before
  const result = replay && entry.test?.comparison?.fingerprint === replay.fingerprint ? entry.test : null

  function selectTurn(value: string) {
    setLoading(true)
    setError("")
    setPreview(null)
    setSelectedTurn(value ? Number(value) : undefined)
  }

  async function check() {
    if (busy) return
    setBusy(true)
    setError("")
    try {
      onChecked(entry.case_id, await testC5Knowledge(entry.case_id, before?.turn))
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Không chạy được ca kiểm thử.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4 border-t bg-muted/15 p-4 text-sm wrap-anywhere">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-semibold">So sánh câu trả lời</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {before ? `Lượt ${before.turn} trong cuộc gọi gốc${replay.history.length ? ` · Giữ nguyên ${replay.history.length} lượt trước đó` : ""}` : "Chọn đúng lượt khách đã hỏi để chạy lại."}
          </p>
        </div>
        <Button size="sm" disabled={busy || loading || !before} onClick={() => void check()}>
          {busy ? <Spinner data-icon="inline-start" /> : null}
          {busy ? "Đang chạy lại…" : "Chạy lại đúng lượt này"}
        </Button>
      </div>
      {preview && preview.options.length > 1 ? (
        <label className="flex min-w-0 flex-col gap-1.5 text-xs text-muted-foreground">
          Lượt cần so sánh
          <select aria-label="Lượt cần so sánh" className="w-full min-w-0 rounded-lg border bg-background px-3 py-2 text-sm text-foreground"
            disabled={busy || loading} value={selectedTurn ?? before?.turn ?? ""} onChange={(event) => selectTurn(event.target.value)}>
            <option value="" disabled>Chọn lượt khách đã hỏi</option>
            {preview.options.map((turn) => <option key={turn.turn} value={turn.turn}>Lượt {turn.turn}: {turn.question}</option>)}
          </select>
        </label>
      ) : null}
      {loading ? <p role="status" className="flex items-center gap-2 text-muted-foreground"><Spinner /> Đang lấy cuộc gọi gốc…</p> : before ? (
        <>
          <div className="grid min-w-0 gap-3 md:grid-cols-2" aria-label="Đối chiếu trước và sau bổ sung">
            <section className="min-w-0 rounded-xl border border-warning/35 bg-warning/5 p-4">
              <h3 className="font-semibold">Trước bổ sung</h3>
              <p className="mt-1 text-xs text-muted-foreground">Câu trả lời đã ghi nhận trong cuộc gọi gốc</p>
              <div className="mt-4 space-y-1.5"><p className="text-xs text-muted-foreground">Khách hỏi</p><p className="whitespace-pre-wrap font-medium">{before.question}</p></div>
              <div className="mt-4 border-t pt-3"><p className="mb-1.5 text-xs text-muted-foreground">Trợ lý trả lời</p><p className="whitespace-pre-wrap leading-relaxed">{before.answer || "Không có câu trả lời được ghi nhận."}</p></div>
            </section>
            <section className={cn("min-w-0 rounded-xl border p-4", result?.status === "pass" && !result.stale ? "border-success/35 bg-success/5" : "bg-background/30")} aria-busy={busy}>
              <h3 className="font-semibold">Sau bổ sung</h3>
              <p className="mt-1 text-xs text-muted-foreground">Chạy lại với tài liệu RAG hiện tại</p>
              <div className="mt-4 space-y-1.5"><p className="text-xs text-muted-foreground">Khách hỏi · giữ nguyên</p><p className="whitespace-pre-wrap font-medium">{before.question}</p></div>
              <div className="mt-4 border-t pt-3" aria-live="polite">
                <p className="mb-1.5 text-xs text-muted-foreground">Trợ lý trả lời</p>
                {busy ? <p className="flex items-center gap-2 text-muted-foreground"><Spinner /> Đang hỏi lại với cùng ngữ cảnh…</p> : result ? <p className="whitespace-pre-wrap leading-relaxed">{result.answer}</p> : <p className="text-muted-foreground">Bấm “Chạy lại đúng lượt này” để xem câu trả lời mới.</p>}
              </div>
            </section>
          </div>
          {!busy && result ? (
            <div className="space-y-1" role="status">
              <p className={cn("font-medium", result.stale ? "text-warning" : result.status === "pass" ? "text-success" : "text-warning")}>
                {result.stale ? "Tài liệu đã thay đổi · Cần chạy lại" : result.status === "pass" ? "Đã lấy được tài liệu bổ sung · Kiểm thử đạt" : "Kiểm thử chưa đạt · Cần xem lại câu trả lời"}
              </p>
              <p className="text-xs text-muted-foreground">{result.changed ? "Câu trả lời đã thay đổi." : "Câu trả lời chưa thay đổi."} {result.reason}</p>
            </div>
          ) : null}
          {replay.history.length ? (
            <details className="rounded-lg border px-3 py-2">
              <summary className="cursor-pointer text-muted-foreground">Ngữ cảnh giữ nguyên · {replay.history.length} lượt</summary>
              <div className="mt-3 space-y-3">{replay.history.map((turn) => (
                <div key={turn.turn} className="space-y-1 border-l-2 pl-3"><p className="text-xs text-muted-foreground">Lượt {turn.turn}</p><p>Khách: {turn.question}</p><p className="text-muted-foreground">Trợ lý: {turn.answer}</p></div>
              ))}</div>
            </details>
          ) : null}
        </>
      ) : preview?.reason !== "select_turn" ? <p className="text-muted-foreground">{preview?.reason === "restricted" ? "Nội dung cuộc gọi gốc đã được xóa theo yêu cầu riêng tư." : "Không tìm thấy cuộc gọi gốc để đối chiếu."}</p> : null}
      {error ? <p role="alert" className="text-destructive">{error}</p> : null}
      <details className="border-t pt-3">
        <summary className="cursor-pointer text-muted-foreground">Tài liệu đã bổ sung</summary>
        <p className="mt-3 whitespace-pre-wrap">{entry.answer}</p>
        <p className="mt-2 text-xs text-muted-foreground">Nguồn xác nhận: {entry.source}</p>
      </details>
    </div>
  )
}

export function ReviewHistory({
  candidates,
  tests,
  knowledge,
  onInspect,
  onChecked,
}: {
  candidates: C5Candidate[]
  tests: C5RegressionCase[]
  knowledge: C5KnowledgeEntry[]
  onInspect: (caseId: string) => void
  onChecked: (caseId: string, check: C5KnowledgeCheck) => void
}) {
  const [expandedId, setExpandedId] = React.useState<string | null>(null)
  const testsById = new Map(tests.map((test) => [test.case_id, test]))
  const candidatesById = new Map(candidates.map((candidate) => [candidate.id, candidate]))
  const knowledgeById = new Map(knowledge.map((entry) => [entry.case_id, entry]))
  const addedIds = new Set([
    ...candidates.filter((candidate) => candidate.published).map((candidate) => candidate.id),
    ...tests.filter((test) => test.doc_exists).map((test) => test.case_id),
    ...knowledgeById.keys(),
  ])
  const added = Array.from(addedIds, (id) => {
    const candidate = candidatesById.get(id)
    const test = testsById.get(id)
    const entry = knowledgeById.get(id)
    return { id, candidate, test, entry, status: testStatus(test, entry) }
  }).sort((a, b) => a.status.order - b.status.order)
  const skipped = candidates.filter((candidate) => !candidate.published &&
    (candidate.approved ? candidate.category !== "knowledge_gap" : candidate.queue_exclusion && !isAgentIssue(candidate)))
  const agentIssues = candidates.filter((candidate) => !candidate.approved && isAgentIssue(candidate))
  const missCount = agentIssues.filter((candidate) => candidate.why?.miss_cause === "rag_missed").length

  return (
    <Tabs defaultValue="added" className="min-w-0 gap-3">
      <TabsList aria-label="Loại kết quả xử lý" className="max-w-full gap-1">
        <TabsTrigger value="added">Đã bổ sung <span className="text-xs tabular-nums">{added.length}</span></TabsTrigger>
        <TabsTrigger value="skipped">Không bổ sung <span className="text-xs tabular-nums">{skipped.length}</span></TabsTrigger>
        <TabsTrigger value="agent">Lỗi trợ lý / tìm kiếm <span className="text-xs tabular-nums">{agentIssues.length}</span></TabsTrigger>
      </TabsList>
      <TabsContent value="added">
        <div className="pane divide-y overflow-hidden">
          {added.length ? added.map(({ id, candidate, test, entry, status }) => (
            <div key={id}>
              <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
                <div className="min-w-0 flex-1 basis-48">
                  <p className="font-medium wrap-anywhere">{entry?.question || test?.question || candidate?.question || "Chưa xác định được câu hỏi"}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                    <span className={cn(entry?.index_state === "indexed" ? "text-success" : "text-muted-foreground")}>
                      {INDEX_STATUS[entry?.index_state ?? "unknown"]}
                    </span>
                    <span className="text-muted-foreground" aria-hidden="true">·</span>
                    <span className={status.tone}>{status.label}</span>
                  </div>
                </div>
                {entry ? (
                  <Button variant="outline" size="sm" aria-expanded={expandedId === id} aria-controls={`c5-added-${id}`}
                    onClick={() => setExpandedId((current) => current === id ? null : id)}>
                    {expandedId === id ? "Thu gọn" : "So sánh trước / sau"}
                  </Button>
                ) : test ? <Button variant="outline" size="sm" onClick={() => onInspect(test.case_id)}>Mở ca kiểm thử</Button> : null}
              </div>
              {entry ? (
                <div id={`c5-added-${id}`} hidden={expandedId !== id}>
                  {expandedId === id ? <KnowledgeResult entry={entry} onChecked={onChecked} /> : null}
                </div>
              ) : null}
            </div>
          )) : <p className="p-5 text-muted-foreground">Chưa có tài liệu nào được đưa vào kho.</p>}
        </div>
      </TabsContent>
      <TabsContent value="skipped">
        <div className="pane divide-y overflow-hidden">
          {skipped.length ? skipped.map((candidate) => (
            <div key={candidate.id}>
              <button
                type="button"
                aria-expanded={expandedId === candidate.id}
                aria-controls={`c5-history-${candidate.id}`}
                className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-muted/45"
                onClick={() => setExpandedId((id) => id === candidate.id ? null : candidate.id)}
              >
                <span className="min-w-0 wrap-anywhere">
                  <span className="block font-medium">{questionLabel(candidate)}</span>
                  <span className="text-xs text-muted-foreground">
                    {candidate.category === "handoff" ? "Chuyển nhân viên chuyên môn" : candidate.approved ? "Đã ra quyết định" : "Hệ thống đã loại"}
                  </span>
                </span>
                <ChevronDown aria-hidden="true" className={`size-4 shrink-0 ${expandedId === candidate.id ? "rotate-180" : ""}`} />
              </button>
              <div id={`c5-history-${candidate.id}`} hidden={expandedId !== candidate.id}>
                {expandedId === candidate.id ? <CandidateReview candidate={candidate} readOnly /> : null}
              </div>
            </div>
          )) : <p className="p-5 text-muted-foreground">Chưa có mục nào ở đây.</p>}
        </div>
      </TabsContent>
      <TabsContent value="agent">
        <p className="mb-2 text-sm text-muted-foreground">
          Dữ liệu shop đã có đáp án nhưng trợ lý vẫn trả lời sai hoặc nói chưa có: sửa trợ lý hoặc tìm kiếm, không viết thêm tài liệu.
          {missCount ? ` Tìm kiếm bỏ sót: ${missCount}.` : ""}
        </p>
        <div className="pane divide-y overflow-hidden">
          {agentIssues.length ? agentIssues.map((candidate) => (
            <div key={candidate.id}>
              <button
                type="button"
                aria-expanded={expandedId === candidate.id}
                aria-controls={`c5-agent-${candidate.id}`}
                className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-muted/45"
                onClick={() => setExpandedId((id) => id === candidate.id ? null : candidate.id)}
              >
                <span className="min-w-0 wrap-anywhere">
                  <span className="block font-medium">{questionLabel(candidate)}</span>
                  <span className="text-xs text-muted-foreground">
                    {candidate.why?.miss_label || "Trợ lý trả lời sai"}
                    {candidate.why?.source_ref ? ` · ${candidate.why.source_ref}` : ""}
                  </span>
                </span>
                <ChevronDown aria-hidden="true" className={`size-4 shrink-0 ${expandedId === candidate.id ? "rotate-180" : ""}`} />
              </button>
              <div id={`c5-agent-${candidate.id}`} hidden={expandedId !== candidate.id}>
                {expandedId === candidate.id ? <CandidateReview candidate={candidate} readOnly /> : null}
              </div>
            </div>
          )) : <p className="p-5 text-muted-foreground">Chưa có mục nào ở đây.</p>}
        </div>
      </TabsContent>
    </Tabs>
  )
}
