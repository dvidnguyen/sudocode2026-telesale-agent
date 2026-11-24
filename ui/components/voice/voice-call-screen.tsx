"use client"

import * as React from "react"
import { Headset, Mic, MicOff, MessageSquareText, PhoneCall, PhoneOff } from "lucide-react"

import { MessageList, type ChatMessage } from "@/components/chat/message-list"
import { Composer } from "@/components/chat/composer"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { endCall, startCall, streamTurn } from "@/lib/api"
import type { CustomerPublic, EndCallResult } from "@/lib/types"
import { voiceBarge, voiceHealth, voiceInterject, voicePickup, voiceTurn, voiceWarmup, type VoiceEvent } from "@/lib/voice/api"
import { MicVAD, type Utterance } from "@/lib/voice/mic"
import { PcmPlayer } from "@/lib/voice/player"
import { cn } from "@/lib/utils"

type Phase = "setup" | "connecting" | "live" | "ended"
type Mode = "voice" | "chat"
type Status = "listening" | "customer" | "thinking" | "agent"
type Measure = { n: number; asr?: number; ttfa?: number; ttfaContent?: number; client?: number }

const DEFAULT_ON = "2026-10-15" // BTC reference_date, like the CLI --on
const STATUS: Record<Status, string> = {
  listening: "Đang nghe",
  customer: "Khách đang nói",
  thinking: "Agent đang xử lý",
  agent: "Agent đang nói",
}
const ECHO_TAIL_MS = 300 // keep the mic closed a moment after the agent's audio ends

let seq = 0
const nextId = () => `m${++seq}`

// Customer-facing call page: call the hotline by voice (mic ↔ agent audio) or text, on the same CallAgent.
// Turn-taking is half-duplex by default (docs/architecture/voice/voicestream/README.md): the mic is closed while the agent speaks; speaking
// while the agent is still working is sent as an interjection and answered right after. With "Cho ngắt lời" (headset)
// the mic stays open: speaking over the agent stops its audio and the stored reply is cut to what was heard.
export function VoiceCallScreen() {
  const [phase, setPhase] = React.useState<Phase>("setup")
  const [mode, setMode] = React.useState<Mode>("voice")
  const [phone, setPhone] = React.useState("")
  const [on, setOn] = React.useState(DEFAULT_ON)
  const [note, setNote] = React.useState<string | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [messages, setMessages] = React.useState<ChatMessage[]>([])
  const [status, setStatus] = React.useState<Status>("listening")
  const [level, setLevel] = React.useState(0)
  const [micOn, setMicOn] = React.useState(true)
  const [busy, setBusy] = React.useState(false)
  const [measures, setMeasures] = React.useState<Measure[]>([])
  const [customer, setCustomer] = React.useState<CustomerPublic | null>(null)
  const [result, setResult] = React.useState<EndCallResult | null>(null)

  const session = React.useRef<string | null>(null)
  const mic = React.useRef<MicVAD | null>(null)
  const player = React.useRef<PcmPlayer | null>(null)
  const busyRef = React.useRef(false)
  const micOnRef = React.useRef(true)
  const turnNo = React.useRef(0)
  const bargeRef = React.useRef(false)
  const [bargeOn, setBargeOn] = React.useState(false)
  // Agent lines of the turn being played, with when each is heard: what the customer heard when they interrupt.
  const spoken = React.useRef<{ text: string; from: number; to: number }[]>([])
  const streamNo = React.useRef(0) // SSE streams consumed so far; audio of a cut stream is dropped
  const cutNo = React.useRef(0) // last stream the customer interrupted
  const runNo = React.useRef(0)

  const add = React.useCallback((role: ChatMessage["role"], text: string, pending = false) => {
    const id = nextId()
    setMessages((ms) => [...ms, { id, role, text, pending, at: new Date().toISOString() }])
    return id
  }, [])
  const update = React.useCallback((id: string, patch: Partial<ChatMessage> | ((m: ChatMessage) => Partial<ChatMessage>)) => {
    setMessages((ms) => ms.map((m) => (m.id === id ? { ...m, ...(typeof patch === "function" ? patch(m) : patch) } : m)))
  }, [])
  const remove = React.useCallback((id: string) => setMessages((ms) => ms.filter((m) => m.id !== id)), [])

  const setBusyBoth = (v: boolean) => {
    busyRef.current = v
    setBusy(v)
  }

  // Lines + audio of one SSE stream (pickup or a turn) into bubbles and the speaker.
  const consume = React.useCallback(
    async (events: AsyncGenerator<VoiceEvent>, opts: { customerId?: string; endedAt?: number } = {}) => {
      let agentId: string | null = null
      let heardAt: number | undefined
      spoken.current = []
      const stream = ++streamNo.current
      let line: { text: string; from: number; to: number } | null = null
      for await (const ev of events) {
        if (ev.type === "transcript") {
          if (ev.queued) {
            agentId = null // the interjection was already shown; its answer gets a new bubble
          } else if (opts.customerId) {
            if (ev.text) update(opts.customerId, { text: ev.text, pending: false })
            else update(opts.customerId, { text: "(không nghe rõ)", pending: false })
          }
        } else if (ev.type === "say") {
          line = ev.kind === "agent" ? { text: ev.text, from: Infinity, to: Infinity } : null
          if (line) spoken.current.push(line)
          if (ev.kind === "agent" || ev.kind === "filler") {
            if (agentId) {
              const id = agentId
              update(id, (m) => ({ text: m.text + (m.text.endsWith(" ") || ev.text.startsWith(" ") ? "" : " ") + ev.text }))
            } else {
              agentId = add("agent", ev.text)
            }
          } else {
            add("agent", ev.text) // hold / ack / pickup / unclear: a short line of its own
          }
        } else if (ev.type === "audio") {
          if (stream <= cutNo.current) continue
          const at = player.current?.play(ev.pcm, ev.sr)
          if (line && at !== undefined) {
            line.from = Math.min(line.from, at)
            line.to = player.current?.until ?? at
          }
          if (heardAt === undefined && at !== undefined) heardAt = at
        } else if (ev.type === "tts_error") {
          setNote("TTS không phản hồi: agent chỉ trả lời bằng chữ (kiểm tra server VieNeu).")
        } else if (ev.type === "done") {
          const l = ev.latency
          if (opts.endedAt !== undefined && l.asr_ms !== undefined) {
            const n = ++turnNo.current
            const client = heardAt !== undefined ? Math.round(heardAt - opts.endedAt) : undefined
            setMeasures((xs) => [...xs, { n, asr: l.asr_ms, ttfa: l.ttfa_ms, ttfaContent: l.ttfa_content_ms, client }])
          }
        } else if (ev.type === "error") {
          setError(`Lượt bị lỗi (${ev.error}). Khách nói lại giúp nhé.`)
        }
      }
    },
    [add, update],
  )

  const runTurn = React.useCallback(
    async (u: Utterance, customerId?: string) => {
      const sid = session.current
      if (!sid) return
      const run = ++runNo.current
      setBusyBoth(true)
      setStatus("thinking")
      const id = customerId ?? add("customer", "…", true)
      try {
        await consume(voiceTurn(sid, u.wav, performance.now() - u.endedAt), { customerId: id, endedAt: u.endedAt })
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
        update(id, { pending: false })
      } finally {
        if (run === runNo.current) {
          setBusyBoth(false)
          if (!player.current?.playing) setStatus("listening")
        }
      }
    },
    [add, consume, update],
  )

  // The customer started speaking over the agent: stop its audio and tell the gateway what was heard.
  const onBarge = React.useCallback(() => {
    const sid = session.current
    if (!sid || !bargeRef.current || !player.current?.playing) return
    const now = performance.now()
    const heard = spoken.current
      .filter((l) => l.from < now)
      .map((l) => {
        const words = l.text.trim().split(/\s+/)
        const part = l.to > l.from ? Math.min(1, (now - l.from) / (l.to - l.from)) : 1
        return words.slice(0, Math.floor(words.length * part)).join(" ")
      })
      .join(" ")
    cutNo.current = streamNo.current
    player.current.stop()
    if (mic.current) mic.current.guarded = false
    setStatus("customer")
    void voiceBarge(sid, heard).catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  const onUtterance = React.useCallback(
    async (u: Utterance) => {
      const sid = session.current
      if (!sid || !micOnRef.current) return
      if (!busyRef.current || cutNo.current === streamNo.current) return runTurn(u) // after a barge-in the gateway queues it behind the cut turn
      // The agent is still working (its audio is not playing, or the mic would be closed): an interjection.
      const id = add("customer", "…", true)
      try {
        const r = await voiceInterject(sid, u.wav)
        if (r.queued) update(id, { text: r.text, pending: false })
        else if (r.text) await runTurn(u, id) // the turn ended meanwhile: a normal turn
        else remove(id)
      } catch (e) {
        remove(id)
        setError(e instanceof Error ? e.message : String(e))
      }
    },
    [add, remove, runTurn, update],
  )

  async function start(next: Mode) {
    if (!phone.trim()) return
    setMode(next)
    setError(null)
    setPhase("connecting")
    try {
      if (next === "voice") {
        player.current = new PcmPlayer(
          () =>
            window.setTimeout(() => {
              if (player.current?.playing) return
              if (mic.current) {
                if (!bargeRef.current) mic.current.reset() // with barge-in the customer may already be mid-sentence
                mic.current.muted = !micOnRef.current
                mic.current.guarded = false
              }
              setStatus(busyRef.current ? "thinking" : "listening")
            }, ECHO_TAIL_MS),
          () => {
            if (mic.current) {
              mic.current.guarded = bargeRef.current
              mic.current.muted = !bargeRef.current || !micOnRef.current // half-duplex unless barge-in is on
            }
            setStatus("agent")
          },
        )
        await player.current.resume() // inside the click: autoplay is allowed
      }
      const res = await startCall({ phone: phone.trim() }, on)
      session.current = res.session_id
      setCustomer(res.customer)
      if (next === "voice") {
        setNote("Đang kiểm tra ASR / TTS…")
        const health = await voiceHealth()
        if (!health.tts.ok) setNote("TTS chưa chạy: agent sẽ trả lời bằng chữ. Xem docs/architecture/voice/voicestream/README.md mục Chạy thử.")
        if (!health.asr.loaded) {
          setNote(`Đang nạp ASR ${health.asr.model} (lần đầu có thể mất khoảng một phút)…`)
          const w = await voiceWarmup()
          if (w.error) throw new Error(`ASR lỗi: ${w.error}`)
        }
        mic.current = new MicVAD({
          onSpeechStart: () => {
            onBarge()
            if (!busyRef.current) setStatus("customer")
          },
          onSpeechEnd: (u) => void onUtterance(u),
          onLevel: (lv) => setLevel(lv),
        })
        await mic.current.start()
        mic.current.muted = true
        setNote(health.tts.ok ? null : "TTS chưa chạy: agent sẽ trả lời bằng chữ.")
        setPhase("live")
        await consume(voicePickup(res.session_id))
        if (!player.current?.playing) {
          mic.current.muted = false
          setStatus("listening")
        }
      } else {
        setNote(null)
        setPhase("live")
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      hangUp(false)
      setPhase("setup")
    }
  }

  async function sendText(text: string) {
    const sid = session.current
    if (!sid || busyRef.current) return
    setBusyBoth(true)
    add("customer", text)
    const id = add("agent", "", true)
    try {
      for await (const ev of streamTurn(sid, text)) {
        if ("chunk" in ev) update(id, (m) => ({ text: m.text + ev.chunk }))
        else if ("error" in ev) setError(`Lượt bị lỗi (${ev.error}).`)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      update(id, { pending: false })
      setBusyBoth(false)
    }
  }

  function hangUp(callEnd = true) {
    mic.current?.stop()
    player.current?.close()
    mic.current = player.current = null
    const sid = session.current
    if (callEnd && sid) {
      setPhase("ended")
      endCall(sid).then(setResult).catch((e) => setError(e instanceof Error ? e.message : String(e)))
    }
  }

  function toggleMic() {
    const v = !micOnRef.current
    micOnRef.current = v
    setMicOn(v)
    if (mic.current && !player.current?.playing) mic.current.muted = !v
  }

  React.useEffect(() => () => {
    mic.current?.stop()
    player.current?.close()
  }, [])

  const who = customer?.status === "known" ? `${customer.honorific ?? ""} ${customer.name ?? ""}`.trim() : "Khách mới"

  if (phase === "setup" || phase === "connecting") {
    return (
      <main className="flex min-h-svh items-center justify-center bg-sidebar p-4">
        <div className="flex w-full max-w-sm flex-col gap-6 rounded-xl border bg-background p-6 shadow-sm">
          <div className="flex items-center gap-2 font-semibold">
            <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Headset className="size-4" />
            </span>
            Gọi tổng đài
          </div>
          <form
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault()
              void start("voice")
            }}
          >
            <label className="flex flex-col gap-1.5 text-sm">
              Số điện thoại của bạn
              <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="0984726714" inputMode="tel" autoFocus />
            </label>
            <label className="flex flex-col gap-1.5 text-sm">
              Ngày gọi (mô phỏng)
              <Input type="date" value={on} onChange={(e) => setOn(e.target.value)} />
            </label>
            <div className="flex gap-2">
              <Button type="submit" className="flex-1" disabled={!phone.trim() || phase === "connecting"}>
                {phase === "connecting" && mode === "voice" ? <Spinner /> : <PhoneCall data-icon="inline-start" />}
                Gọi
              </Button>
              <Button type="button" variant="outline" className="flex-1" disabled={!phone.trim() || phase === "connecting"} onClick={() => void start("chat")}>
                <MessageSquareText data-icon="inline-start" />
                Nhắn tin
              </Button>
            </div>
          </form>
          {note ? <p className="text-sm text-muted-foreground">{note}</p> : null}
          {error ? <p className="text-sm text-destructive">{error}</p> : null}
          <p className="text-xs text-muted-foreground">Gọi bằng giọng nói cần quyền micro. Nên dùng tai nghe để agent không tự nghe lại tiếng của mình.</p>
        </div>
      </main>
    )
  }

  return (
    <main className="flex h-svh flex-col bg-sidebar">
      <header className="flex items-center gap-3 border-b bg-background px-4 py-3">
        <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
          <Headset className="size-4" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm font-semibold">{who}</span>
          <span className="text-xs text-muted-foreground">{mode === "voice" ? "Cuộc gọi thoại" : "Nhắn tin"} · ngày {on}</span>
        </div>
        {phase === "live" && mode === "voice" ? (
          <>
            <Badge variant={status === "listening" ? "secondary" : "default"} className="gap-1.5">
              <span className={cn("size-2 rounded-full bg-current", status !== "listening" && "animate-pulse")} />
              {STATUS[status]}
            </Badge>
            <div className="hidden h-2 w-20 overflow-hidden rounded-full bg-muted sm:block" aria-label="mức âm micro">
              <div className="h-full bg-primary transition-[width]" style={{ width: `${Math.round(level * 100)}%` }} />
            </div>
            <label className="flex items-center gap-1.5 text-xs text-muted-foreground" title="Cần tai nghe: loa ngoài có thể làm agent tự ngắt lời mình">
              <Switch
                checked={bargeOn}
                onCheckedChange={(v) => {
                  bargeRef.current = v
                  setBargeOn(v)
                }}
                aria-label="Cho ngắt lời"
              />
              Cho ngắt lời
            </label>
            <Button size="icon" variant={micOn ? "outline" : "secondary"} onClick={toggleMic} aria-label={micOn ? "Tắt micro" : "Bật micro"}>
              {micOn ? <Mic /> : <MicOff />}
            </Button>
          </>
        ) : null}
        {phase === "live" ? (
          <Button variant="destructive" size="sm" onClick={() => hangUp()}>
            <PhoneOff data-icon="inline-start" />
            Kết thúc
          </Button>
        ) : null}
      </header>
      {note || error ? (
        <div className="border-b bg-background px-4 py-2 text-sm">
          {note ? <span className="text-muted-foreground">{note} </span> : null}
          {error ? <span className="text-destructive">{error}</span> : null}
        </div>
      ) : null}
      <div className="flex min-h-0 flex-1">
        <div className="flex min-w-0 flex-1 flex-col bg-background">
          <MessageList messages={messages} customerName={who} />
          {phase === "live" ? (
            <Composer onSend={(t) => void sendText(t)} busy={busy} />
          ) : (
            <div className="border-t p-4 text-sm">
              {result ? (
                <span>
                  Đã kết thúc cuộc gọi · kết quả <b>{result.outcome ?? "—"}</b> · ghi {result.writes.length} mục vào bộ nhớ
                </span>
              ) : (
                <span className="flex items-center gap-2 text-muted-foreground">
                  <Spinner /> Đang ghi bộ nhớ cuộc gọi…
                </span>
              )}
            </div>
          )}
        </div>
        {mode === "voice" ? (
          <aside className="hidden w-64 shrink-0 flex-col gap-2 border-l bg-background p-3 text-xs md:flex">
            <span className="font-medium">Số đo mỗi lượt (ms)</span>
            <table className="w-full tabular-nums">
              <thead className="text-muted-foreground">
                <tr>
                  <th className="text-left font-normal">#</th>
                  <th className="text-right font-normal">ASR</th>
                  <th className="text-right font-normal">TTFA</th>
                  <th className="text-right font-normal">nội dung</th>
                </tr>
              </thead>
              <tbody>
                {measures.map((m) => (
                  <tr key={m.n}>
                    <td>{m.n}</td>
                    <td className="text-right">{m.asr ?? "—"}</td>
                    <td className="text-right">{m.ttfa ?? "—"}</td>
                    <td className="text-right">{m.ttfaContent ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-muted-foreground">
              TTFA = từ lúc khách ngừng nói đến audio đầu tiên (gồm cả câu chờ); &quot;nội dung&quot; = câu trả lời thật. Đo phía server cộng độ trễ cắt câu của trình duyệt.
            </p>
          </aside>
        ) : null}
      </div>
    </main>
  )
}
