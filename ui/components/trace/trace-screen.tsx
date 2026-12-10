"use client"

import * as React from "react"
import Link from "next/link"
import { Lightbulb, RefreshCw, ThumbsDown, ThumbsUp } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { ApiError, getTrace, listCalls, proposeC5Gap } from "@/lib/api"
import { TopicSelect } from "@/components/knowledge-gaps/topic-select"
import { identityLabel, ms, usd, who } from "@/lib/format"
import type { CallSummary, GuardEvent, JudgeResult, TraceRow } from "@/lib/types"

function GuardBadges({ events }: { events: GuardEvent[] }) {
  if (!events.length) return <span className="text-muted-foreground">–</span>
  return (
    <div className="flex flex-wrap gap-1">
      {events.flatMap((ev, i) =>
        ev.kinds.map((k) => (
          <Tooltip key={`${i}-${k}`}>
            <TooltipTrigger render={<Badge variant={ev.action === "fallback" ? "destructive" : ev.action === "flag" ? "outline" : "secondary"} />}>
              {k}
            </TooltipTrigger>
            <TooltipContent className="max-w-xs">
              {ev.action === "flag" ? "Jev cờ cho QA" : ev.action === "fallback" ? "Sinh lại vẫn sai → câu cố định" : "Đã sinh lại"}
              {ev.removed ? `: “${ev.removed}”` : ""}
            </TooltipContent>
          </Tooltip>
        )),
      )}
    </div>
  )
}

function JudgeBadges({ verify, tools }: { verify: JudgeResult | null | undefined; tools: JudgeResult[] }) {
  const items: React.ReactNode[] = []
  for (const t of tools) {
    const d = t.decision
    items.push(
      <Badge key={`t-${t.tool}`} variant={t.error ? "outline" : d?.approved ? "secondary" : "destructive"}>
        {t.tool?.replace("__", ".")}: {t.error ? "lỗi" : d?.approved ? "duyệt" : d?.action === "block" ? "chặn" : "từ chối"}
      </Badge>,
    )
  }
  if (verify?.decision?.findings?.length) {
    for (const f of verify.decision.findings) items.push(<Badge key={`v-${f}`} variant="outline">judge:{f}</Badge>)
  } else if (verify && !verify.error) {
    items.push(<Badge key="v-ok" variant="ghost">verify ok</Badge>)
  }
  if (verify?.error) items.push(<Badge key="v-err" variant="outline">verify lỗi</Badge>)
  return items.length ? <div className="flex flex-wrap gap-1">{items}</div> : <span className="text-muted-foreground">–</span>
}

function ToolList({ row }: { row: TraceRow }) {
  if (!row.tool_calls.length) return <span className="text-muted-foreground">–</span>
  return (
    <ul className="flex flex-col gap-0.5 font-mono text-xs">
      {row.tool_calls.map((c, i) => (
        <li key={i}>
          <Tooltip>
            <TooltipTrigger render={<span className={c.result?.error ? "text-destructive" : undefined} />}>{c.name.replace("__", ".")}</TooltipTrigger>
            <TooltipContent className="max-w-sm font-mono text-[11px] whitespace-pre-wrap">{JSON.stringify(c.args)}</TooltipContent>
          </Tooltip>
        </li>
      ))}
    </ul>
  )
}

// Per-turn trace of one call: what the model heard and said, tools, guard layers 1 and 2, latency.
export function TraceScreen() {
  const [calls, setCalls] = React.useState<CallSummary[] | null>(null)
  const [sessionId, setSessionId] = React.useState<string>("")
  // Rows of the selected call; `for` says which call they belong to (stale while another loads).
  const [trace, setTrace] = React.useState<{ for: string; rows: TraceRow[] } | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [reloads, setReloads] = React.useState(0)
  const [proposeTurn, setProposeTurn] = React.useState<{ turn: number; question: string; topic: string | null } | null>(null)
  const [proposing, setProposing] = React.useState(false)
  const [notice, setNotice] = React.useState<string | null>(null)

  React.useEffect(() => {
    let cancelled = false
    listCalls()
      .then((list) => {
        if (cancelled) return
        setCalls(list)
        setError(null)
        setSessionId((current) => current || list[0]?.session_id || "")
      })
      .catch(() => {
        if (cancelled) return
        setCalls([])
        setError("Không kết nối được gateway.")
      })
    return () => {
      cancelled = true
    }
  }, [reloads])

  React.useEffect(() => {
    if (!sessionId) return
    let cancelled = false
    getTrace(sessionId)
      .then((t) => {
        if (!cancelled) setTrace({ for: sessionId, rows: t.turns })
      })
      .catch(() => {
        if (!cancelled) setTrace({ for: sessionId, rows: [] })
      })
    return () => {
      cancelled = true
    }
  }, [sessionId, reloads])
  const rows = trace?.for === sessionId ? trace.rows : null

  async function submitProposal() {
    if (!sessionId || !proposeTurn || proposing) return
    const q = proposeTurn.question.trim()
    if (q.length < 2) return
    setProposing(true)
    try {
      const res = await proposeC5Gap({ session_id: sessionId, turn: proposeTurn.turn, question: q, topic: proposeTurn.topic })
      setNotice(res.created ? `Đã thêm candidate ${res.case_id.slice(0, 12)}… vào hàng đợi C.5.` : "Candidate này đã có sẵn trong C.5.")
      setError(null)
      setProposeTurn(null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Không thể đề xuất candidate C.5.")
    } finally {
      setProposing(false)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-2 px-4 pt-1 pb-3">
        <h1 className="mr-2 font-semibold">Trace</h1>
        <Select
          items={Object.fromEntries((calls ?? []).map((c) => [c.session_id, `${who(c.customer)} · ${identityLabel(c.identity)} · ${c.started_at.slice(11, 16)}`]))}
          value={sessionId}
          onValueChange={(v) => setSessionId(v ?? "")}
        >
          <SelectTrigger className="w-72" aria-label="Chọn cuộc gọi">
            <SelectValue placeholder="Chọn cuộc gọi" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {(calls ?? []).map((c) => (
                <SelectItem key={c.session_id} value={c.session_id}>
                  {who(c.customer)} · {identityLabel(c.identity)} · {c.started_at.slice(11, 16)}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <Button variant="ghost" size="icon-sm" onClick={() => setReloads((n) => n + 1)} aria-label="Tải lại">
          <RefreshCw />
        </Button>
        {notice ? (
          <Link href="/knowledge-gaps" className="text-xs text-primary underline underline-offset-4">
            {notice}
          </Link>
        ) : null}
        {error ? <span className="text-sm text-destructive">{error}</span> : null}
      </div>
      {!sessionId ? (
        <Empty className="flex-1">
          <EmptyHeader>
            <EmptyTitle>Chưa có cuộc gọi</EmptyTitle>
            <EmptyDescription>Mở một cuộc ở mục Hội thoại rồi quay lại đây.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : rows === null ? (
        <div className="flex flex-col gap-2 p-4">
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-full" />
        </div>
      ) : (
        <ScrollArea className="min-h-0 flex-1 px-4 pb-3">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-10">#</TableHead>
                <TableHead className="w-24">Route</TableHead>
                <TableHead className="min-w-36">Khách</TableHead>
                <TableHead className="min-w-64">Agent</TableHead>
                <TableHead className="w-40">Tool</TableHead>
                <TableHead className="w-32">Guard</TableHead>
                <TableHead className="w-32">Jev</TableHead>
                <TableHead className="w-20 text-right">TTFT</TableHead>
                <TableHead className="w-20 text-right">Tổng</TableHead>
                <TableHead className="w-24 text-right">Token · $</TableHead>
                <TableHead className="w-28">C.5</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.turn} className="[&>td]:py-3 [&>td]:align-top">
                  <TableCell className="tabular-nums">{r.turn}</TableCell>
                  <TableCell>
                    <span className="font-mono text-xs">{r.route ?? r.intent ?? "–"}</span>
                  </TableCell>
                  <TableCell className="min-w-36 max-w-56 whitespace-pre-wrap">{r.customer_text || <span className="text-muted-foreground italic">lượt kết thúc</span>}</TableCell>
                  <TableCell className="min-w-64 max-w-96 whitespace-pre-wrap">
                    {r.agent_text}
                    {r.lesson_versions?.length ? <p className="mt-2 text-xs text-muted-foreground">Bài học đã dùng · {r.lesson_versions.map(x => `${x.id} v${x.version}`).join(", ")}</p> : null}
                    {r.fallback ? <Badge variant="destructive" className="ml-1">fallback:{r.fallback}</Badge> : null}
                  </TableCell>
                  <TableCell>
                    <ToolList row={r} />
                  </TableCell>
                  <TableCell>
                    <GuardBadges events={r.guard} />
                  </TableCell>
                  <TableCell>
                    <JudgeBadges verify={r.judge} tools={r.judge_tool} />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {ms(r.ttft_ms)}
                    {r.ttft_content_ms && r.ttft_content_ms !== r.ttft_ms ? <span className="block text-xs whitespace-normal text-muted-foreground">nội dung {ms(r.ttft_content_ms)}</span> : null}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{ms(r.total_ms)}</TableCell>
                  <TableCell className="text-right text-xs tabular-nums">
                    {r.tokens ? `${r.tokens.input}·${r.tokens.output}` : "–"}
                    <span className="block text-muted-foreground">
                      {r.cost_usd != null ? usd(r.cost_usd) : r.tokens ? "chưa có giá model" : "–"}
                    </span>
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-col items-start gap-1">
                      {r.feedback?.vote === "up" ? (
                        <Badge variant="outline" className="gap-1 text-success">
                          <ThumbsUp className="size-3" /> tốt
                        </Badge>
                      ) : r.feedback?.vote === "down" ? (
                        <Badge variant="destructive" className="gap-1">
                          <ThumbsDown className="size-3" /> chưa ổn
                        </Badge>
                      ) : null}
                      {r.customer_text ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-7 px-2 text-xs"
                          onClick={() => setProposeTurn({ turn: r.turn, question: r.customer_text, topic: null })}
                        >
                          <Lightbulb data-icon="inline-start" />
                          Đề xuất
                        </Button>
                      ) : null}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </ScrollArea>
      )}
      <Dialog open={proposeTurn !== null} onOpenChange={(o) => !o && setProposeTurn(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Đề xuất lỗ hổng C.5 · Lượt {proposeTurn?.turn}</DialogTitle>
            <DialogDescription>Đẩy câu hỏi chưa rõ hoặc thiếu dữ liệu sang hàng đợi duyệt trên trang Lỗ hổng kiến thức.</DialogDescription>
          </DialogHeader>
          {proposeTurn ? (
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="trace-propose-q">Câu hỏi khách (tự động che PII khi lưu)</FieldLabel>
                <Textarea
                  id="trace-propose-q"
                  rows={3}
                  value={proposeTurn.question}
                  onChange={(e) => setProposeTurn((p) => p && { ...p, question: e.target.value })}
                />
              </Field>
              <TopicSelect value={proposeTurn.topic} onChange={(topic) => setProposeTurn((p) => p && { ...p, topic })} />
            </FieldGroup>
          ) : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setProposeTurn(null)} disabled={proposing}>
              Huỷ
            </Button>
            <Button onClick={() => void submitProposal()} disabled={proposing || (proposeTurn?.question.trim().length ?? 0) < 2}>
              {proposing ? <Spinner data-icon="inline-start" /> : null}
              Đẩy vào hàng đợi C.5
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
