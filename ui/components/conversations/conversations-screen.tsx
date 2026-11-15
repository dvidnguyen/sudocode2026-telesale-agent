"use client"

import * as React from "react"
import { PhoneOff, RefreshCw } from "lucide-react"

import { CallBriefPanel } from "@/components/brief/call-brief-panel"
import { Composer } from "@/components/chat/composer"
import { MessageList, type ChatMessage } from "@/components/chat/message-list"
import { EndCallSummary } from "@/components/conversations/end-call-summary"
import { NewCallDialog } from "@/components/conversations/new-call-dialog"
import { MemoryTimeline } from "@/components/timeline/memory-timeline"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ApiError, endCall, getCall, getTimeline, listCalls, startCall, streamTurn } from "@/lib/api"
import { CHANNEL_LABEL, OUTCOME_LABEL, identityLabel, who } from "@/lib/format"
import type { CallBrief, CallSummary, CustomerPublic, EndCallResult, Identity, Timeline, TurnRow } from "@/lib/types"
import { cn } from "@/lib/utils"

type Active = {
  sessionId: string
  customer: CustomerPublic | null
  brief: CallBrief
  messages: ChatMessage[]
  turns: TurnRow[]
  result: EndCallResult | null
}

function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.code === "gateway_down" ? "Không kết nối được gateway." : e.message
  return "Có lỗi xảy ra."
}

function CallListItem({ call, selected, onSelect }: { call: CallSummary; selected: boolean; onSelect: () => void }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={cn(
        "flex w-full flex-col gap-1 rounded-lg px-3 py-2 text-left text-sm transition-colors hover:bg-muted",
        selected && "bg-primary/10 text-primary",
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="truncate font-medium">{who(call.customer)}</span>
        <span className="shrink-0 text-xs text-muted-foreground">{call.started_at.slice(11, 16)}</span>
      </div>
      <div className="truncate text-xs text-muted-foreground">
        {identityLabel(call.identity)} · {CHANNEL_LABEL[call.channel] ?? call.channel} · {call.n_turns} lượt
      </div>
      {call.ended ? (
        <Badge variant="outline" className="w-fit">
          {call.outcome ? (OUTCOME_LABEL[call.outcome] ?? call.outcome) : "đã kết thúc"}
        </Badge>
      ) : null}
    </button>
  )
}

// Inbox: calls opened on this gateway (left), the live chat (middle), Call Brief + memory timeline (right).
export function ConversationsScreen() {
  const [calls, setCalls] = React.useState<CallSummary[] | null>(null)
  const [active, setActive] = React.useState<Active | null>(null)
  // Timeline of the customer of the active call; `for` says which customer it belongs to (stale while loading).
  const [timeline, setTimeline] = React.useState<{ for: string; data: Timeline } | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [starting, setStarting] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const [startError, setStartError] = React.useState<string | null>(null)

  const refreshCalls = React.useCallback(async () => {
    try {
      setCalls(await listCalls())
      setError(null)
    } catch (e) {
      setError(errorText(e))
      setCalls((c) => c ?? [])
    }
  }, [])

  React.useEffect(() => {
    let cancelled = false
    listCalls()
      .then((list) => {
        if (!cancelled) setCalls(list)
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError(errorText(e))
          setCalls([])
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  const customerId = active?.customer?.status === "known" ? active.customer.customer_id : undefined
  const ended = Boolean(active?.result)
  React.useEffect(() => {
    if (!customerId) return
    let cancelled = false
    getTimeline(customerId)
      .then((data) => {
        if (!cancelled) setTimeline({ for: customerId, data })
      })
      .catch(() => {
        if (!cancelled) setTimeline({ for: customerId, data: { episodes: [], events: [] } })
      })
    return () => {
      cancelled = true
    }
  }, [customerId, ended]) // refetched after end_call: the call just written shows up

  async function open(sessionId: string) {
    try {
      const detail = await getCall(sessionId)
      const messages: ChatMessage[] = detail.turns.flatMap((t) => [
        ...(t.customer_text ? [{ id: `${t.turn}-c`, role: "customer" as const, text: t.customer_text }] : []),
        { id: `${t.turn}-a`, role: "agent" as const, text: t.agent_text },
      ])
      setActive({ sessionId, customer: detail.customer, brief: detail.brief, messages, turns: detail.turns, result: detail.result })
      setError(null)
    } catch (e) {
      setError(errorText(e))
    }
  }

  async function onStart(identity: Identity, on: string): Promise<boolean> {
    setStarting(true)
    setStartError(null)
    try {
      const started = await startCall(identity, on)
      setActive({ sessionId: started.session_id, customer: started.customer, brief: started.brief, messages: [], turns: [], result: null })
      await refreshCalls()
      return true
    } catch (e) {
      setStartError(errorText(e))
      return false
    } finally {
      setStarting(false)
    }
  }

  async function onSend(text: string) {
    if (!active || busy) return
    const sessionId = active.sessionId
    const n = active.turns.length + 1
    setBusy(true)
    setActive((a) => a && { ...a, messages: [...a.messages, { id: `${n}-c`, role: "customer", text }, { id: `${n}-a`, role: "agent", text: "", pending: true }] })
    try {
      for await (const ev of streamTurn(sessionId, text)) {
        if ("chunk" in ev) {
          setActive((a) => a && { ...a, messages: a.messages.map((m) => (m.id === `${n}-a` ? { ...m, text: m.text + ev.chunk } : m)) })
        } else if ("done" in ev) {
          const row = ev.turn
          setActive(
            (a) =>
              a && {
                ...a,
                turns: [...a.turns, row],
                customer: row.customer ?? a.customer,
                brief: row.brief ?? a.brief,
                messages: a.messages.map((m) => (m.id === `${n}-a` ? { ...m, text: row.agent_text || m.text, pending: false } : m)),
              },
          )
        } else {
          setError(`Lượt lỗi: ${ev.error}`)
          setActive((a) => a && { ...a, messages: a.messages.map((m) => (m.id === `${n}-a` ? { ...m, pending: false } : m)) })
        }
      }
    } catch (e) {
      setError(errorText(e))
      setActive((a) => a && { ...a, messages: a.messages.map((m) => (m.id === `${n}-a` ? { ...m, pending: false } : m)) })
    } finally {
      setBusy(false)
      void refreshCalls()
    }
  }

  async function onEnd() {
    if (!active || busy) return
    setBusy(true)
    try {
      const result = await endCall(active.sessionId)
      setActive((a) => a && { ...a, result })
      await refreshCalls()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-[260px_minmax(0,1fr)] xl:grid-cols-[260px_minmax(0,1fr)_380px]">
      <aside className="flex min-h-0 flex-col border-r">
        <div className="flex h-12 items-center justify-between gap-2 border-b px-3">
          <span className="text-sm font-semibold">Cuộc gọi</span>
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="icon-sm" onClick={() => void refreshCalls()} aria-label="Tải lại">
              <RefreshCw />
            </Button>
            <NewCallDialog onStart={onStart} pending={starting} error={startError} />
          </div>
        </div>
        <ScrollArea className="min-h-0 flex-1">
          <div className="flex flex-col gap-0.5 p-2">
            {calls === null ? (
              <>
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </>
            ) : calls.length === 0 ? (
              <p className="p-3 text-sm text-muted-foreground">Chưa có cuộc nào. Bấm “Cuộc mới”.</p>
            ) : (
              calls.map((c) => <CallListItem key={c.session_id} call={c} selected={c.session_id === active?.sessionId} onSelect={() => void open(c.session_id)} />)
            )}
          </div>
        </ScrollArea>
      </aside>

      <section className="flex min-h-0 flex-col">
        {active ? (
          <>
            <div className="flex h-12 items-center justify-between gap-2 border-b px-4">
              <div className="flex min-w-0 items-center gap-2">
                <span className="truncate text-sm font-semibold">{who(active.customer)}</span>
                {active.customer?.status === "known" ? <Badge variant="outline" className="font-mono">{active.customer.customer_id}</Badge> : null}
                {Object.keys(active.brief).length ? <Badge variant="secondary">Call Brief</Badge> : null}
              </div>
              {!active.result ? (
                <Button variant="outline" size="sm" onClick={() => void onEnd()} disabled={busy}>
                  <PhoneOff data-icon="inline-start" />
                  Kết thúc
                </Button>
              ) : null}
            </div>
            {error ? <p className="border-b bg-destructive/5 px-4 py-2 text-sm text-destructive">{error}</p> : null}
            <MessageList messages={active.messages} />
            {active.result ? <EndCallSummary result={active.result} /> : <Composer onSend={onSend} busy={busy} disabled={false} />}
          </>
        ) : (
          <Empty className="flex-1">
            <EmptyHeader>
              <EmptyTitle>Chọn một cuộc gọi</EmptyTitle>
              <EmptyDescription>{error ?? "Hoặc bắt đầu cuộc mới bằng số điện thoại, Zalo ID hay Facebook ID của khách."}</EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
      </section>

      <aside className="hidden min-h-0 flex-col border-l xl:flex">
        <Tabs defaultValue="brief" className="flex min-h-0 flex-1 flex-col gap-0">
          <TabsList className="m-2 shrink-0">
            <TabsTrigger value="brief">Call Brief</TabsTrigger>
            <TabsTrigger value="timeline">Dòng thời gian</TabsTrigger>
          </TabsList>
          <TabsContent value="brief" className="min-h-0 flex-1">
            <ScrollArea className="h-full">{active ? <CallBriefPanel brief={active.brief} /> : <p className="p-4 text-sm text-muted-foreground">Chưa chọn cuộc gọi.</p>}</ScrollArea>
          </TabsContent>
          <TabsContent value="timeline" className="min-h-0 flex-1">
            <ScrollArea className="h-full">
              {!active ? (
                <p className="p-4 text-sm text-muted-foreground">Chưa chọn cuộc gọi.</p>
              ) : !customerId ? (
                <p className="p-4 text-sm text-muted-foreground">Khách chưa nhận diện, chưa có bộ nhớ.</p>
              ) : timeline?.for !== customerId ? (
                <div className="flex flex-col gap-2 p-4">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              ) : (
                <MemoryTimeline timeline={timeline.data} />
              )}
            </ScrollArea>
          </TabsContent>
        </Tabs>
      </aside>
    </div>
  )
}
