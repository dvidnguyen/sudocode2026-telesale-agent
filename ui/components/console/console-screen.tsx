"use client"

import * as React from "react"
import Link from "next/link"
import { PanelLeftClose, PanelLeftOpen, RotateCcw, Square } from "lucide-react"

import { CallBriefPanel } from "@/components/brief/call-brief-panel"
import { Composer } from "@/components/chat/composer"
import { MessageList, type ChatMessage } from "@/components/chat/message-list"
import { MemoryPanel } from "@/components/console/memory-panel"
import { SetupPanel, type StartConfig } from "@/components/console/setup-panel"
import { StepsPanel, type TurnSteps } from "@/components/console/steps-panel"
import { VoiceStage } from "@/components/console/voice-stage"
import { BrandLogo } from "@/components/brand-logo"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { useVoiceCall } from "@/components/voice/use-voice-call"
import { ApiError, endCall, getTrace } from "@/lib/api"
import { getCustomerDetail, getOptions, startConsoleCall, streamSteps, type AsrState, type ConsoleOptions, type CustomerDetail } from "@/lib/console"
import { CHANNEL_LABEL, ms, who } from "@/lib/format"
import type { CallBrief, CustomerPublic, EndCallResult, Identity, TraceRow, TurnRow } from "@/lib/types"
import { cn } from "@/lib/utils"

type Active = { sessionId: string; mode: StartConfig["mode"]; channel: string; on: string; identity: Identity; customer: CustomerPublic | null; brief: CallBrief }

function errorText(e: unknown) {
  if (e instanceof ApiError) return e.code === "gateway_down" ? "Không kết nối được gateway." : e.message
  return "Có lỗi xảy ra."
}

// Test site: left = setup (channel, customer, LLM, ASR), middle = chat, right = what happens inside (steps, memory, brief).
export function ConsoleScreen() {
  const [options, setOptions] = React.useState<ConsoleOptions | null>(null)
  const [loadError, setLoadError] = React.useState<string | null>(null)
  const [active, setActive] = React.useState<Active | null>(null)
  const [messages, setMessages] = React.useState<ChatMessage[]>([])
  const [turns, setTurns] = React.useState<TurnSteps[]>([])
  const [before, setBefore] = React.useState<CustomerDetail | null>(null)
  const [after, setAfter] = React.useState<CustomerDetail | null>(null)
  const [notes, setNotes] = React.useState<TraceRow[]>([])
  const [result, setResult] = React.useState<EndCallResult | null>(null)
  const [starting, setStarting] = React.useState(false)
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    getOptions().then(setOptions).catch((e) => setLoadError(errorText(e)))
  }, [])

  const [voiceLive, setVoiceLive] = React.useState(false)
  const [setupOpen, setSetupOpen] = React.useState(true)

  // ⌘B / Ctrl+B folds the setup panel, like the sidebar of the operations site.
  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "b" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        setSetupOpen((v) => !v)
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [])
  const sessionRef = React.useRef<string | null>(null)

  // After any turn: a customer identified mid-call refreshes the header and brief; observe notes feed the memory tab.
  function afterTurn(row: TurnRow) {
    const sid = sessionRef.current
    if (!sid) return
    if (row.customer || row.brief) setActive((a) => a && { ...a, customer: row.customer ?? a.customer, brief: row.brief ?? a.brief })
    void getTrace(sid).then((r) => sessionRef.current === sid && setNotes(r.turns)).catch(() => undefined)
  }
  const call = useVoiceCall({ onTurn: afterTurn })

  function reset() {
    call.reset()
    sessionRef.current = null
    setVoiceLive(false)
    setActive(null)
    setMessages([])
    setTurns([])
    setBefore(null)
    setAfter(null)
    setNotes([])
    setResult(null)
    setError(null)
  }

  async function start(cfg: StartConfig) {
    reset()
    setStarting(true)
    try {
      if (cfg.mode === "voice") await call.prepare() // inside the click: autoplay is allowed
      const r = await startConsoleCall(cfg.identity, cfg.on, cfg.channel)
      sessionRef.current = r.session_id
      setActive({ sessionId: r.session_id, mode: cfg.mode, channel: cfg.channel, on: cfg.on, identity: cfg.identity, customer: r.customer, brief: r.brief })
      if (cfg.mode === "voice") {
        // Not awaited: it lasts until the pick-up line is over.
        call.connect(r.session_id, () => setVoiceLive(true), cfg.voiceInput).catch((e: unknown) => call.setError(e instanceof Error ? e.message : String(e)))
      }
      if (r.customer?.customer_id) setBefore(await getCustomerDetail(r.customer.customer_id, cfg.on).catch(() => null))
    } catch (e) {
      call.hangUp() // the speaker opened for a voice call that never started
      setError(errorText(e))
    } finally {
      setStarting(false)
    }
  }

  async function send(text: string) {
    if (!active) return
    const n = turns.length + 1
    const now = new Date().toISOString()
    setBusy(true)
    setError(null)
    setMessages((m) => [...m, { id: `${n}-c`, role: "customer", text, at: now, turn: n }, { id: `${n}-a`, role: "agent", text: "", pending: true, turn: n }])
    setTurns((t) => [...t, { turn: n, text, steps: [], done: false }])
    try {
      for await (const ev of streamSteps(active.sessionId, text)) {
        if ("step" in ev) {
          setTurns((t) => t.map((x) => (x.turn === n ? { ...x, steps: [...x.steps, ev.step] } : x)))
        } else if ("chunk" in ev) {
          setMessages((m) => m.map((x) => (x.id === `${n}-a` ? { ...x, text: x.text + ev.chunk } : x)))
        } else if ("done" in ev) {
          const row = ev.turn
          setTurns((t) => t.map((x) => (x.turn === n ? { ...x, done: true, total_ms: row.total_ms } : x)))
          setMessages((m) => m.map((x) => (x.id === `${n}-a` ? { ...x, text: row.agent_text || x.text, at: row.at, pending: false } : x)))
          afterTurn(row)
        } else {
          setError(`Lượt lỗi: ${ev.error}`)
          setMessages((m) => m.map((x) => (x.id === `${n}-a` ? { ...x, pending: false } : x)))
        }
      }
    } catch (e) {
      setError(errorText(e))
      setMessages((m) => m.map((x) => (x.id === `${n}-a` ? { ...x, pending: false } : x)))
    } finally {
      setBusy(false)
    }
  }

  async function finish() {
    if (!active) return
    call.hangUp()
    setBusy(true)
    try {
      setResult(await endCall(active.sessionId))
      const id = active.customer?.customer_id
      if (id) setAfter(await getCustomerDetail(id, active.on).catch(() => null))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const ended = result !== null
  const setupLabel = setupOpen ? "Thu gọn thiết lập" : "Mở thiết lập"

  return (
    <div className="flex h-dvh min-h-0 flex-col bg-background">
      <header className="flex items-center gap-3 border-b px-4 py-2.5">
        <Tooltip>
          <TooltipTrigger
            render={<Button variant="ghost" size="icon-sm" onClick={() => setSetupOpen((v) => !v)} aria-label={setupLabel} aria-expanded={setupOpen} aria-controls="console-setup" />}
          >
            {setupOpen ? <PanelLeftClose /> : <PanelLeftOpen />}
          </TooltipTrigger>
          <TooltipContent side="bottom">{setupLabel} (⌘B)</TooltipContent>
        </Tooltip>
        <BrandLogo className="h-5" />
        <h1 className="font-semibold">Test Console</h1>
        <Badge variant="outline">dành cho tester</Badge>
        <span className="flex-1" />
        <Link href="/conversations" className="text-sm text-muted-foreground hover:text-foreground">
          Site vận hành →
        </Link>
      </header>
      <div
        className={cn(
          "grid min-h-0 flex-1 grid-cols-1 transition-[grid-template-columns] duration-300 ease-out motion-reduce:transition-none",
          setupOpen ? "lg:grid-cols-[320px_minmax(0,1fr)_440px]" : "lg:grid-cols-[0px_minmax(0,1fr)_440px]",
        )}
      >
        {/* Folded, not unmounted: the choices made in the setup panel stay. */}
        <aside
          id="console-setup"
          inert={!setupOpen}
          className={cn("min-h-0 min-w-0 overflow-hidden border-b lg:border-b-0", setupOpen ? "lg:border-r" : "max-lg:hidden")}
        >
          <ScrollArea className="h-full lg:w-80">
            {options ? (
              <SetupPanel options={options} onStart={(c) => void start(c)} starting={starting} locked={!!active && !ended} onAsr={(a: AsrState) => setOptions((o) => o && { ...o, asr: a })} />
            ) : loadError ? (
              <p className="p-4 text-sm text-destructive">{loadError}</p>
            ) : (
              <div className="flex flex-col gap-3 p-4">
                <Skeleton className="h-9" />
                <Skeleton className="h-9" />
                <Skeleton className="h-9" />
              </div>
            )}
          </ScrollArea>
        </aside>

        <main className="flex min-h-0 flex-col">
          {active ? (
            <>
              <div className="flex items-center gap-2 border-b px-4 py-2 text-sm">
                <span className="font-medium">{who(active.customer)}</span>
                <span className="text-muted-foreground">
                  {CHANNEL_LABEL[active.channel] ?? active.channel}
                  {active.customer?.customer_id ? ` · ${active.customer.customer_id}` : " · chưa có trong CRM"} · ngày {active.on}
                </span>
                <span className="flex-1" />
                {ended ? (
                  <Button size="sm" variant="outline" onClick={reset}>
                    <RotateCcw data-icon="inline-start" />
                    Cuộc mới
                  </Button>
                ) : (
                  <Button size="sm" variant="outline" onClick={() => void finish()} disabled={busy}>
                    {busy ? <Spinner data-icon="inline-start" /> : <Square data-icon="inline-start" />}
                    Kết thúc & ghi memory
                  </Button>
                )}
              </div>
              {active.mode === "voice" ? (
                <VoiceStage call={call} live={voiceLive} ended={ended} customerName={active.customer?.name ?? undefined} />
              ) : (
                <MessageList messages={messages} customerName={active.customer?.name ?? undefined} />
              )}
              {error ? <p className="border-t px-4 py-2 text-sm text-destructive">{error}</p> : null}
              {active.mode === "chat" ? <Composer onSend={(t) => void send(t)} busy={busy} disabled={ended} voice={!!options?.asr} /> : null}
            </>
          ) : (
            <div className="flex flex-1 items-center justify-center p-8 text-center text-sm text-muted-foreground">
              {error ?? "Chọn kênh, khách và model ở bên trái rồi bấm Bắt đầu chat."}
            </div>
          )}
        </main>

        <aside className="min-h-0 border-t lg:border-t-0 lg:border-l">
          <Tabs defaultValue="steps" className="flex h-full min-h-0 flex-col gap-0">
            <TabsList className="mx-3 mt-2 shrink-0">
              <TabsTrigger value="steps">Các bước</TabsTrigger>
              <TabsTrigger value="memory">Memory</TabsTrigger>
              <TabsTrigger value="brief">Call Brief</TabsTrigger>
            </TabsList>
            <TabsContent value="steps" className="min-h-0 flex-1">
              <ScrollArea className="h-full">
                {active?.mode === "voice" ? (
                  <div className="flex flex-col gap-2 p-4 text-sm">
                    <p className="text-muted-foreground">Gọi thoại chưa có các bước của graph, chỉ có thời gian mỗi lượt (từ lúc khách ngừng nói).</p>
                    {call.measures.map((m) => (
                      <p key={m.n} className="font-mono text-xs">
                        Lượt {m.n} · ASR {ms(m.asr ?? null)} · tiếng đầu {ms(m.ttfa ?? null)} · nội dung {ms(m.ttfaContent ?? null)}
                      </p>
                    ))}
                  </div>
                ) : (
                  <StepsPanel turns={turns} />
                )}
              </ScrollArea>
            </TabsContent>
            <TabsContent value="memory" className="min-h-0 flex-1">
              <ScrollArea className="h-full">
                <MemoryPanel before={before} after={after} notes={notes} result={result} />
              </ScrollArea>
            </TabsContent>
            <TabsContent value="brief" className="min-h-0 flex-1">
              <ScrollArea className="h-full">
                {active && Object.keys(active.brief).length ? <CallBriefPanel brief={active.brief} /> : <p className="p-4 text-sm text-muted-foreground">Khách mới hoặc memory tắt: không có Call Brief.</p>}
              </ScrollArea>
            </TabsContent>
          </Tabs>
        </aside>
      </div>
    </div>
  )
}
