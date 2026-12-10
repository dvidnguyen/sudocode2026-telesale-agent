"use client"

import * as React from "react"
import { useSearchParams } from "next/navigation"
import { CircleCheck, PanelRightClose, PanelRightOpen, Sparkles, UserRoundPlus } from "lucide-react"

import { Composer } from "@/components/chat/composer"
import { MessageList, type ChatMessage } from "@/components/chat/message-list"
import { CallList } from "@/components/conversations/call-list"
import { CallPanel } from "@/components/conversations/call-panel"
import { CopilotCard } from "@/components/copilot/copilot-card"
import { EndCallSummary } from "@/components/conversations/end-call-summary"
import { listKnowledgeQueueSessions } from "@/components/conversations/knowledge-queue-sessions"
import { NewCallDialog } from "@/components/conversations/new-call-dialog"
import { LiquidGlass } from "@/components/glass/liquid-glass"
import { TopicSelect } from "@/components/knowledge-gaps/topic-select"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { initials } from "@/components/user-menu"
import {
  ApiError,
  copilotStep,
  endCall,
  getCall,
  getCopilot,
  getTimeline,
  listCalls,
  patchCall,
  sendReply,
  setCallMode,
  startCall,
  streamTurn,
  submitTurnFeedback,
} from "@/lib/api"
import { FEEDBACK_REASON_LABEL, STATUS_LABEL, who } from "@/lib/format"
import type { CallBrief, CallMode, CallSummary, CopilotPending, CustomerPublic, EndCallResult, Identity, Timeline, TurnFeedback, TurnRow } from "@/lib/types"
import { cn } from "@/lib/utils"

export type StaffUser = { name: string }

type Active = {
  sessionId: string
  model: string | null
  cost_usd: number | null
  identity: Identity
  on: string
  channel: string
  startedAt: string
  assignee: string | null
  customer: CustomerPublic | null
  brief: CallBrief
  messages: ChatMessage[]
  turns: TurnRow[]
  result: EndCallResult | null
  mode: CallMode
  draft: CopilotPending | null // copilot: what waits for the staff member
}

function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.code === "gateway_down" ? "Không kết nối được gateway." : e.message
  return "Có lỗi xảy ra."
}

function messagesOf(turns: TurnRow[]): ChatMessage[] {
  return turns.flatMap((t) => [
    ...(t.customer_text ? [{ id: `${t.turn}-c`, role: "customer" as const, text: t.customer_text, at: t.at, turn: t.turn }] : []),
    { id: `${t.turn}-a`, ...replyOf(t) },
  ])
}

// Who the customer heard on a turn: the agent, or a staff member who used, edited or replaced its suggestion.
function replyOf(t: TurnRow): Omit<ChatMessage, "id"> {
  const c = t.copilot
  return {
    role: c ? "staff" : "agent",
    text: t.agent_text,
    at: t.at,
    turn: t.turn,
    feedback: t.feedback ?? null,
    note: c ? (!c.edited ? "dùng gợi ý" : c.suggested ? "sửa gợi ý" : "tự viết") : undefined,
  }
}

async function loadActive(sessionId: string): Promise<Active> {
  const d = await getCall(sessionId)
  const draft = d.mode === "copilot" && !d.ended ? (await getCopilot(sessionId)).pending : null
  const messages = messagesOf(d.turns)
  if (draft) messages.push({ id: `${d.turns.length + 1}-c`, role: "customer", text: draft.customer_text, turn: d.turns.length + 1 })
  return {
    sessionId: d.session_id, model: d.model, cost_usd: d.cost_usd, identity: d.identity, on: d.on, channel: d.channel, startedAt: d.started_at, assignee: d.assignee,
    customer: d.customer, brief: d.brief, messages, turns: d.turns, result: d.result, mode: d.mode, draft,
  }
}

type DownDraft = {
  turn: number
  customerQuestion: string
  reason: string
  note: string
  createGap: boolean
  question: string
  topic: string | null
}

// Inbox: calls opened on this gateway (left), the live chat (middle), customer + call facts, Call Brief and
// memory timeline (right). `user` is the logged-in staff member (null when the auth gate is off).
function useHeight<T extends HTMLElement>(): [React.RefCallback<T>, number] {
  const [height, setHeight] = React.useState(0)
  const ref = React.useCallback((el: T | null) => {
    if (!el) return
    const observer = new ResizeObserver(() => setHeight(el.offsetHeight))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  return [ref, height]
}

export function ConversationsScreen({ user }: { user: StaffUser | null }) {
  const params = useSearchParams() // ?session=<id> opens that call, ?new=1 opens the new-call dialog (⌘K palette)
  const wantedSession = params.get("session")
  const [calls, setCalls] = React.useState<CallSummary[] | null>(null)
  const [knowledgeSessions, setKnowledgeSessions] = React.useState<ReadonlySet<string>>(() => new Set())
  const [knowledgeReloads, setKnowledgeReloads] = React.useState(0)
  const [active, setActive] = React.useState<Active | null>(null)
  // Timeline of the customer of the active call; `for` says which customer it belongs to (stale while loading).
  const [timeline, setTimeline] = React.useState<{ for: string; data: Timeline } | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [opening, setOpening] = React.useState<string | null>(null)
  const wantedRef = React.useRef<string | null>(null)
  const [starting, setStarting] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const [startError, setStartError] = React.useState<string | null>(null)
  const [panelOpen, setPanelOpen] = React.useState(true)
  const [downDraft, setDownDraft] = React.useState<DownDraft | null>(null)
  const [savingFeedback, setSavingFeedback] = React.useState(false)
  // The bars float over the messages: their heights become the list's top / bottom padding.
  const [headRef, headHeight] = useHeight<HTMLDivElement>()
  const [dockRef, dockHeight] = useHeight<HTMLDivElement>()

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

  React.useEffect(() => {
    let cancelled = false
    listKnowledgeQueueSessions().then((sessions) => {
      if (!cancelled) setKnowledgeSessions(sessions)
    }).catch(() => {
      // C.5 may be disabled on this gateway. The conversation list is still usable.
    })
    return () => { cancelled = true }
  }, [knowledgeReloads])

  React.useEffect(() => {
    if (!wantedSession) return
    let cancelled = false
    loadActive(wantedSession)
      .then((a) => {
        if (!cancelled) setActive(a)
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(errorText(e))
      })
    return () => {
      cancelled = true
    }
  }, [wantedSession])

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

  // The row is picked at the click; the call follows when it has loaded. The last click wins.
  async function open(sessionId: string) {
    wantedRef.current = sessionId
    setOpening(sessionId)
    try {
      const next = await loadActive(sessionId)
      if (wantedRef.current !== sessionId) return
      setActive(next)
      setError(null)
    } catch (e) {
      if (wantedRef.current === sessionId) setError(errorText(e))
    } finally {
      if (wantedRef.current === sessionId) setOpening(null)
    }
  }

  async function onStart(identity: Identity, on: string): Promise<boolean> {
    setStarting(true)
    setStartError(null)
    try {
      const started = await startCall(identity, on)
      const list = await listCalls()
      setCalls(list)
      const summary = list.find((c) => c.session_id === started.session_id)
      setActive({
        sessionId: started.session_id, model: summary?.model ?? null, cost_usd: null, identity, on, channel: summary?.channel ?? "hotline", startedAt: summary?.started_at ?? new Date().toISOString(),
        assignee: null, customer: started.customer, brief: started.brief, messages: [], turns: [], result: null, mode: "auto", draft: null,
      })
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
    const now = new Date().toISOString()
    setBusy(true)
    setActive((a) => a && { ...a, messages: [...a.messages, { id: `${n}-c`, role: "customer", text, at: now, turn: n }, { id: `${n}-a`, role: "agent", text: "", pending: true, turn: n }] })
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
                cost_usd: row.call_cost_usd ?? a.cost_usd,
                customer: row.customer ?? a.customer,
                brief: row.brief ?? a.brief,
                messages: a.messages.map((m) => (m.id === `${n}-a` ? { ...m, text: row.agent_text || m.text, at: row.at, pending: false, turn: row.turn, feedback: row.feedback ?? null } : m)),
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

  async function onMode(mode: CallMode) {
    if (!active || busy) return
    try {
      await setCallMode(active.sessionId, mode)
      setActive((a) => a && { ...a, mode })
      setError(null)
    } catch (e) {
      setError(errorText(e))
    }
  }

  // Runs one copilot step of the open call; `apply` puts its result on screen (skipped when another call was opened).
  async function copilot<T>(step: (sessionId: string) => Promise<T>, apply: (a: Active, value: T) => Active, undo?: (a: Active) => Active) {
    if (!active || busy) return
    const sessionId = active.sessionId
    const onSame = (fn: (a: Active) => Active) => setActive((a) => (a && a.sessionId === sessionId ? fn(a) : a))
    setBusy(true)
    try {
      const value = await step(sessionId)
      onSame((a) => apply(a, value))
      setError(null)
    } catch (e) {
      setError(errorText(e))
      if (undo) onSame(undo)
    } finally {
      setBusy(false)
      void refreshCalls()
    }
  }

  function onSuggest(text: string) {
    if (!active || busy) return
    const n = active.turns.length + 1
    setActive((a) => a && { ...a, messages: [...a.messages, { id: `${n}-c`, role: "customer", text, at: new Date().toISOString(), turn: n }] })
    void copilot(
      (id) => copilotStep(id, "suggest", { text }),
      (a, draft) => ({ ...a, draft }),
      (a) => ({ ...a, messages: a.messages.filter((m) => m.id !== `${n}-c`) }),
    )
  }

  function onSendReply(text: string, acknowledged: boolean) {
    void copilot(
      (id) => sendReply(id, text, acknowledged),
      (a, row) => ({
        ...a,
        draft: null,
        turns: [...a.turns, row],
        customer: row.customer ?? a.customer,
        brief: row.brief ?? a.brief,
        messages: [...a.messages, { id: `${row.turn}-a`, ...replyOf(row) }],
      }),
    )
  }

  async function onEnd() {
    if (!active || busy) return
    setBusy(true)
    try {
      const result = await endCall(active.sessionId)
      setActive((a) => a && { ...a, result, cost_usd: result.cost_usd ?? a.cost_usd, draft: null })
      setKnowledgeReloads((count) => count + 1)
      await refreshCalls()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  async function onAssign(assignee: string | null) {
    if (!active) return
    try {
      const summary = await patchCall(active.sessionId, { assignee })
      setActive((a) => a && { ...a, assignee: summary.assignee })
      await refreshCalls()
    } catch (e) {
      setError(errorText(e))
    }
  }

  function applyFeedback(turn: number, feedback: TurnFeedback) {
    setActive(
      (a) =>
        a && {
          ...a,
          turns: a.turns.map((t) => (t.turn === turn ? { ...t, feedback } : t)),
          messages: a.messages.map((m) => (m.role !== "customer" && m.turn === turn ? { ...m, feedback } : m)),
        },
    )
  }

  async function onFeedback(turn: number, vote: "up" | "down", _agentText: string, existing?: TurnFeedback | null) {
    if (!active || savingFeedback) return
    if (vote === "up") {
      setSavingFeedback(true)
      try {
        const res = await submitTurnFeedback(active.sessionId, turn, { vote: "up" })
        applyFeedback(turn, res)
        setError(null)
      } catch (e) {
        setError(errorText(e))
      } finally {
        setSavingFeedback(false)
      }
      return
    }
    const turnRow = active.turns.find((t) => t.turn === turn)
    const customerQuestion = turnRow?.customer_text ?? ""
    const reason = existing?.reason ?? "thieu_kien_thuc"
    setDownDraft({
      turn,
      customerQuestion,
      reason,
      note: existing?.note ?? "",
      createGap: !existing?.proposed_case_id && reason === "thieu_kien_thuc",
      question: customerQuestion,
      topic: null,
    })
  }

  async function submitDownFeedback() {
    if (!active || !downDraft || savingFeedback) return
    setSavingFeedback(true)
    try {
      const res = await submitTurnFeedback(active.sessionId, downDraft.turn, {
        vote: "down",
        reason: downDraft.reason,
        note: downDraft.note.trim() || undefined,
        create_gap: downDraft.createGap,
        question: downDraft.createGap ? downDraft.question.trim() || undefined : undefined,
        topic: downDraft.createGap ? downDraft.topic : undefined,
      })
      applyFeedback(downDraft.turn, res)
      if (res.proposed_case_id) setKnowledgeReloads((count) => count + 1)
      setDownDraft(null)
      setError(null)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setSavingFeedback(false)
    }
  }

  const mine = Boolean(user && active?.assignee === user.name)

  // While another call loads, the shown one takes no action: the picked row already names the other customer.
  const locked = busy || (opening !== null && opening !== active?.sessionId)

  return (
    <div data-slot="panes" className={cn("grid min-h-0 flex-1 grid-cols-1 md:grid-cols-[240px_minmax(0,1fr)] lg:grid-cols-[340px_minmax(0,1fr)]", panelOpen && "xl:grid-cols-[340px_minmax(0,1fr)_340px]")}>
      <CallList
        calls={calls}
        knowledgeSessions={knowledgeSessions}
        selectedId={opening ?? active?.sessionId ?? null}
        onSelect={(id) => void open(id)}
        onRefresh={() => {
          void refreshCalls()
          setKnowledgeReloads((count) => count + 1)
        }}
        action={<NewCallDialog onStart={onStart} pending={starting} error={startError} initialOpen={params.get("new") === "1"} />}
      />

      <section className="relative flex min-h-0 min-w-0 flex-col">
        {active ? (
          <>
            <div ref={headRef} className="absolute inset-x-0 top-0 z-10 isolate rounded-[22px]">
              <LiquidGlass />
              <div className="flex min-h-15 items-center justify-between gap-2 px-4 py-2">
              <div className="flex min-w-0 flex-1 items-center gap-3 overflow-hidden">
                <Avatar className="size-9">
                  <AvatarFallback>{active.customer?.name ? initials(active.customer.name) : "?"}</AvatarFallback>
                </Avatar>
                <div className="flex min-w-0 flex-col gap-0.5">
                  <span className="truncate text-sm font-semibold">{who(active.customer)}</span>
                  <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <span aria-hidden className={cn("size-1.5 shrink-0 rounded-full", active.result ? "bg-muted-foreground/50" : "bg-success")} />
                    <span className="shrink-0">{active.result ? STATUS_LABEL.ended : STATUS_LABEL.open}</span>
                    <span className="truncate">· {active.assignee ?? "Chưa phân công"}</span>
                    {active.model ? <Badge variant="outline" className="hidden font-mono 2xl:inline-flex">{active.model}</Badge> : null}
                  </div>
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                {!active.result ? (
                  <Tooltip>
                    <TooltipTrigger
                      render={<Button variant="outline" size="sm" onClick={() => void onAssign(mine ? null : user?.name ?? null)} disabled={!user || locked} />}
                    >
                      <UserRoundPlus data-icon="inline-start" />
                      <span className="max-2xl:sr-only">{mine ? "Bỏ nhận" : "Nhận xử lý"}</span>
                    </TooltipTrigger>
                    <TooltipContent>{user ? (mine ? "Trả lại hàng chờ" : `Phân công cho ${user.name}`) : "Đăng nhập để nhận xử lý"}</TooltipContent>
                  </Tooltip>
                ) : null}
                {!active.result ? (
                  <Button variant="outline" size="sm" onClick={() => void onEnd()} disabled={locked}>
                    <CircleCheck data-icon="inline-start" />
                    <span className="max-lg:sr-only">Xử lý xong</span>
                  </Button>
                ) : null}
                <Button variant="ghost" size="icon-sm" className="hidden xl:inline-flex" onClick={() => setPanelOpen((o) => !o)} aria-label={panelOpen ? "Ẩn bảng bên phải" : "Hiện bảng bên phải"}>
                  {panelOpen ? <PanelRightClose /> : <PanelRightOpen />}
                </Button>
              </div>
            </div>
              {error ? <p className="px-4 pb-2 text-sm text-destructive">{error}</p> : null}
            </div>
            <MessageList
              messages={active.messages}
              customerName={who(active.customer)}
              onFeedback={onFeedback}
              feedbackDisabled={savingFeedback || Boolean(active.result?.deleted)}
              inset={{ top: headHeight, bottom: dockHeight }}
              className={cn("transition-opacity duration-300", locked && !busy && "opacity-50")}
            />
            <div ref={dockRef} className="absolute inset-x-0 bottom-0 z-10 isolate rounded-[22px]">
              <LiquidGlass />
              {active.result ? (
              <EndCallSummary result={active.result} />
            ) : active.draft ? (
              <CopilotCard
                key={`${active.sessionId}-${active.turns.length}-${active.draft.kind}-${active.draft.text}-${active.draft.actions.map((x) => x.id).join()}`}
                sessionId={active.sessionId}
                pending={active.draft}
                busy={locked}
                onSend={onSendReply}
                onRewrite={(hint) => void copilot((id) => copilotStep(id, "rewrite", { hint }), (a, draft) => ({ ...a, draft }))}
                onDecide={(approve, reason, edits) => void copilot((id) => copilotStep(id, "decide", { approve, reason, edits }), (a, draft) => ({ ...a, draft }))}
              />
            ) : (
              <Composer
                onSend={active.mode === "copilot" ? onSuggest : onSend}
                busy={locked}
                disabled={false}
                copilot={active.mode === "copilot"}
                tools={
                  <Button
                    type="button"
                    role="switch"
                    aria-checked={active.mode === "copilot"}
                    variant={active.mode === "copilot" ? "default" : "outline"}
                    onClick={() => void onMode(active.mode === "copilot" ? "auto" : "copilot")}
                    disabled={locked}
                  >
                    <Sparkles data-icon="inline-start" />
                    Copilot
                  </Button>
                }
              />
            )}
            </div>
          </>
        ) : (
          <Empty className="flex-1">
            <EmptyHeader>
              <EmptyTitle>Chọn một hội thoại</EmptyTitle>
              <EmptyDescription>{error ?? "Hoặc bắt đầu cuộc mới bằng số điện thoại, Zalo ID hay Facebook ID của khách."}</EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
      </section>

      {panelOpen ? (
        <aside data-slot="brief-panel" className="hidden min-h-0 flex-col border-l xl:flex">
          {active ? (
            <CallPanel
              identity={active.identity}
              customer={active.customer}
              channel={active.channel}
              on={active.on}
              startedAt={active.startedAt}
              assignee={active.assignee}
              nTurns={active.turns.length}
              costUsd={active.cost_usd}
              brief={active.brief}
              timeline={timeline && timeline.for === customerId ? timeline.data : null}
              customerId={customerId}
            />
          ) : (
            <p className="p-4 text-sm text-muted-foreground">Chưa chọn hội thoại.</p>
          )}
        </aside>
      ) : null}

      <Dialog open={downDraft !== null} onOpenChange={(o) => !o && setDownDraft(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Góp ý câu trả lời · Lượt {downDraft?.turn}</DialogTitle>
            <DialogDescription>Ghi nhận feedback nhân viên cho vòng cải tiến C.5 (ghi chú tự động che PII).</DialogDescription>
          </DialogHeader>
          {downDraft ? (
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="fb-reason">Nguyên nhân</FieldLabel>
                <Select
                  items={FEEDBACK_REASON_LABEL}
                  value={downDraft.reason}
                  onValueChange={(v) =>
                    setDownDraft((d) =>
                      d && v ? { ...d, reason: v, createGap: v === "thieu_kien_thuc" ? true : d.createGap } : d,
                    )
                  }
                >
                  <SelectTrigger id="fb-reason" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {Object.entries(FEEDBACK_REASON_LABEL).map(([k, label]) => (
                        <SelectItem key={k} value={k}>
                          {label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="fb-note">Ghi chú (tuỳ chọn)</FieldLabel>
                <Textarea
                  id="fb-note"
                  rows={2}
                  value={downDraft.note}
                  onChange={(e) => setDownDraft((d) => d && { ...d, note: e.target.value })}
                  placeholder="Mô tả ngắn điểm agent trả lời chưa ổn…"
                />
              </Field>
              <Field orientation="horizontal">
                <div className="flex flex-1 flex-col gap-0.5">
                  <FieldLabel htmlFor="fb-propose">Đẩy thành candidate C.5</FieldLabel>
                  <FieldDescription>Tạo ngay một mục chờ duyệt ở trang Lỗ hổng kiến thức.</FieldDescription>
                </div>
                <Switch
                  id="fb-propose"
                  checked={downDraft.createGap}
                  onCheckedChange={(checked) => setDownDraft((d) => d && { ...d, createGap: checked })}
                />
              </Field>
              {downDraft.createGap ? (
                <>
                  <Field>
                    <FieldLabel htmlFor="fb-question">Câu hỏi cần bổ sung kiến thức</FieldLabel>
                    <Textarea
                      id="fb-question"
                      rows={2}
                      value={downDraft.question}
                      onChange={(e) => setDownDraft((d) => d && { ...d, question: e.target.value })}
                    />
                  </Field>
                  <TopicSelect value={downDraft.topic} onChange={(topic) => setDownDraft((d) => d && { ...d, topic })} />
                </>
              ) : null}
            </FieldGroup>
          ) : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setDownDraft(null)} disabled={savingFeedback}>
              Huỷ
            </Button>
            <Button onClick={() => void submitDownFeedback()} disabled={savingFeedback}>
              {savingFeedback ? <Spinner data-icon="inline-start" /> : null}
              Lưu góp ý
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
