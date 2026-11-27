"use client"

import * as React from "react"

import type { ChatMessage } from "@/components/chat/message-list"
import { streamTurn } from "@/lib/api"
import type { TurnRow } from "@/lib/types"
import { voiceBarge, voiceHealth, voiceInterject, voicePickup, voiceTurn, voiceWarmup, type VoiceEvent } from "@/lib/voice/api"
import { MicVAD, type Utterance } from "@/lib/voice/mic"
import { PcmPlayer } from "@/lib/voice/player"
import { ServerMic, type StreamEvent } from "@/lib/voice/stream"

export type VoiceStatus = "listening" | "customer" | "thinking" | "agent"
export type Measure = { n: number; asr?: number; ttfa?: number; ttfaContent?: number; client?: number }

export const STATUS: Record<VoiceStatus, string> = {
  listening: "Đang nghe",
  customer: "Khách đang nói",
  thinking: "Agent đang xử lý",
  agent: "Agent đang nói",
}
const ECHO_TAIL_MS = 300 // keep the mic closed a moment after the agent's audio ends

let seq = 0
const nextId = () => `m${++seq}`

// One voice call in the browser (mic ↔ agent audio) on an already started session; shared by /call and the Test Console.
// Turn-taking is half-duplex by default (docs/architecture/voice/voicestream/README.md): the mic is closed while the agent speaks; speaking
// while the agent is still working is sent as an interjection and answered right after. With "Cho ngắt lời" (headset)
// the mic stays open: speaking over the agent stops its audio and the stored reply is cut to what was heard.
export function useVoiceCall({ onTurn }: { onTurn?: (row: TurnRow) => void } = {}) {
  const [note, setNote] = React.useState<string | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [messages, setMessages] = React.useState<ChatMessage[]>([])
  const [status, setStatus] = React.useState<VoiceStatus>("listening")
  const [micOn, setMicOn] = React.useState(true)
  const [busy, setBusy] = React.useState(false)
  const [measures, setMeasures] = React.useState<Measure[]>([])
  const [bargeOn, setBargeOn] = React.useState(false)

  const session = React.useRef<string | null>(null)
  const mic = React.useRef<MicVAD | ServerMic | null>(null)
  const player = React.useRef<PcmPlayer | null>(null)
  const micLevel = React.useRef(0) // read every frame by the meters: a ref, not state
  const busyRef = React.useRef(false)
  const micOnRef = React.useRef(true)
  const turnNo = React.useRef(0)
  const bargeRef = React.useRef(false)
  // Agent lines of the turn being played, with when each is heard: what the customer heard when they interrupt.
  const spoken = React.useRef<{ text: string; from: number; to: number }[]>([])
  const streamNo = React.useRef(0) // SSE streams consumed so far; audio of a cut stream is dropped
  const cutNo = React.useRef(0) // last stream the customer interrupted
  const runNo = React.useRef(0)
  const callNo = React.useRef(0) // bumps on hang up: a connect still in progress gives up
  const epoch = React.useRef(0) // bumps on reset: late events of the previous call are dropped
  const onTurnRef = React.useRef(onTurn)
  React.useEffect(() => {
    onTurnRef.current = onTurn
  })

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
      const of = epoch.current
      for await (const ev of events) {
        if (of !== epoch.current) return
        if (ev.type === "transcript") {
          if (ev.queued) {
            agentId = null // the interjection was already shown; its answer gets a new bubble
          } else if (opts.customerId) {
            // the bubble shows what the agent reads: numbers, phones and product names normalized
            if (ev.text) update(opts.customerId, { text: ev.normalized || ev.text, pending: false })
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
        } else if (ev.type === "turn") {
          onTurnRef.current?.(ev.row as TurnRow)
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

  /** Opens the speaker. Call inside the click that starts the call (browser autoplay rules). */
  async function prepare() {
    player.current?.close()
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
    await player.current.resume()
  }

  // "server" input: turns cut by the gateway arrive as `turn_start` … `turn_end`; each turn's events are fed to `consume`.
  const channels = React.useRef(new Map<number, Channel>())
  const openTurns = React.useRef(0)
  const onStreamEvent = React.useCallback(
    (e: StreamEvent) => {
      if (e.type === "speech_start") {
        onBarge()
        if (!busyRef.current) setStatus("customer")
      } else if (e.type === "turn_start") {
        const ch = new Channel()
        channels.current.set(e.turn, ch)
        openTurns.current += 1
        setBusyBoth(true)
        setStatus("thinking")
        const id = add("customer", "…", true)
        const endedAt = performance.now() - e.lag_ms
        void consume(ch.events(), { customerId: id, endedAt })
          .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
          .finally(() => {
            openTurns.current = Math.max(0, openTurns.current - 1)
            if (openTurns.current === 0) {
              setBusyBoth(false)
              if (!player.current?.playing) setStatus("listening")
            }
          })
      } else if (e.type === "turn_end") {
        channels.current.get(e.turn)?.close()
        channels.current.delete(e.turn)
      } else if (e.type === "interject") {
        if (e.queued) add("customer", e.text)
      } else if ("turn" in e && typeof e.turn === "number" && channels.current.has(e.turn)) {
        channels.current.get(e.turn)?.put(e as VoiceEvent)
      } else if (e.type === "error") {
        setError(`Lỗi voice stream (${e.error}).`)
      }
    },
    [add, consume, onBarge],
  )

  /** Checks ASR / TTS, opens the mic, then plays the agent's pick-up line. `onLive` fires once the call can be used.
   * `input`: "browser" = VAD in the browser, one WAV per turn (old); "server" = mic streamed, the gateway cuts turns. */
  async function connect(sessionId: string, onLive?: () => void, input: "browser" | "server" = "browser") {
    const call = ++callNo.current
    const gone = () => call !== callNo.current
    session.current = sessionId
    setNote("Đang kiểm tra ASR / TTS…")
    const health = await voiceHealth()
    if (gone()) return
    if (!health.tts.ok) setNote("TTS chưa chạy: agent sẽ trả lời bằng chữ. Xem docs/architecture/voice/voicestream/README.md mục Chạy thử.")
    if (!health.asr.loaded) {
      setNote(`Đang nạp ASR ${health.asr.model} (lần đầu có thể mất khoảng một phút)…`)
      const w = await voiceWarmup()
      if (gone()) return
      if (w.error) throw new Error(`ASR lỗi: ${w.error}`)
    }
    channels.current.forEach((c) => c.close())
    channels.current.clear()
    openTurns.current = 0
    const next =
      input === "server"
        ? new ServerMic(sessionId, {
            onEvent: onStreamEvent,
            onLevel: (lv) => (micLevel.current = lv),
            onClose: (code) => {
              if (code !== 1000 && code !== 1005 && !gone()) setError(`WebSocket voice đóng (mã ${code}).`)
            },
          })
        : new MicVAD({
            onSpeechStart: () => {
              onBarge()
              if (!busyRef.current) setStatus("customer")
            },
            onSpeechEnd: (u) => void onUtterance(u),
            onLevel: (lv) => (micLevel.current = lv),
          })
    mic.current = next
    await next.start()
    if (gone()) return next.stop()
    next.muted = true
    setNote(health.tts.ok ? null : "TTS chưa chạy: agent sẽ trả lời bằng chữ.")
    onLive?.()
    await consume(voicePickup(sessionId))
    if (!gone() && !player.current?.playing) {
      next.muted = false
      setStatus("listening")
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

  /** Closes the mic and the speaker; the session itself is ended by the caller. */
  const hangUp = React.useCallback(() => {
    callNo.current += 1
    mic.current?.stop()
    player.current?.close()
    mic.current = player.current = null
    micLevel.current = 0
  }, [])

  const reset = React.useCallback(() => {
    hangUp()
    epoch.current += 1
    runNo.current += 1
    session.current = null
    turnNo.current = 0
    busyRef.current = false
    micOnRef.current = true
    setMessages([])
    setMeasures([])
    setStatus("listening")
    setMicOn(true)
    setBusy(false)
    setNote(null)
    setError(null)
  }, [hangUp])

  /** A text-only call on the same hook (`sendText`). */
  const openText = (sessionId: string) => {
    session.current = sessionId
  }

  function toggleMic() {
    const v = !micOnRef.current
    micOnRef.current = v
    setMicOn(v)
    if (mic.current && !player.current?.playing) mic.current.muted = !v
  }

  function setBarge(v: boolean) {
    bargeRef.current = v
    setBargeOn(v)
  }

  React.useEffect(() => hangUp, [hangUp])

  /** 0..1 loudness of whoever is talking now, for the meters. */
  const level = React.useCallback(() => (player.current?.playing ? player.current.level() : micLevel.current), [])

  return { messages, status, note, error, setError, setNote, micOn, bargeOn, busy, measures, level, prepare, connect, openText, sendText, hangUp, reset, toggleMic, setBarge }
}

// Events of one server-cut turn, handed to `consume` as an async generator.
class Channel {
  private items: VoiceEvent[] = []
  private wake: (() => void) | null = null
  private done = false

  put(e: VoiceEvent) {
    this.items.push(e)
    this.wake?.()
  }

  close() {
    this.done = true
    this.wake?.()
  }

  async *events(): AsyncGenerator<VoiceEvent> {
    while (true) {
      const e = this.items.shift()
      if (e) {
        yield e
        continue
      }
      if (this.done) return
      await new Promise<void>((ok) => (this.wake = ok))
      this.wake = null
    }
  }
}
