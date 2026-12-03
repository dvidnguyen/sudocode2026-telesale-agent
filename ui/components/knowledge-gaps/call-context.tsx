"use client"

import * as React from "react"
import { ChevronDown, Code2, ExternalLink } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Skeleton } from "@/components/ui/skeleton"
import { FEEDBACK_REASON_LABEL, OUTCOME_LABEL, humanRouteLabel } from "@/lib/format"
import type { C5Candidate, C5CandidateContext } from "@/lib/types"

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

export function CallContextPane({
  candidate,
  context,
  loading,
}: {
  candidate: C5Candidate
  context: C5CandidateContext | null
  loading: boolean
}) {
  const [showTech, setShowTech] = React.useState(false)
  const contextId = React.useId()
  const highlightSet = React.useMemo(() => new Set(context?.highlight_turns ?? []), [context])

  function scrollToTurn(turnNo: number) {
    const el = document.getElementById(`${contextId}-turn-${turnNo}`)
    el?.scrollIntoView({ behavior: "smooth", block: "center" })
  }

  const turnsWithTech = React.useMemo(
    () => (context?.turns ?? []).filter((t) => t.tool_calls.length > 0 || t.retrieved_docs.length > 0 || t.guard.length > 0),
    [context],
  )

  return (
    <div className="flex flex-col gap-4">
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
                  id={`${contextId}-turn-${t.turn}`}
                  className={
                    isHit
                      ? "rounded-lg border-2 border-warning/60 bg-warning/5 p-3 text-xs"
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
                <div key={o.source_id} className="rounded-md border bg-card p-2">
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
                <div key={t.turn} className="flex flex-col gap-1.5 rounded-md border bg-card p-2.5">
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
                                ? "h-auto max-w-full whitespace-normal break-all border-warning/50 py-0.5 font-mono text-warning"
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
