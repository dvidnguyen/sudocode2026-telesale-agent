"use client"

import * as React from "react"

import { asrTest } from "@/lib/console"
import { voiceWarmup } from "@/lib/voice/api"
import { MicVAD } from "@/lib/voice/mic"

const PAUSE_MS = 500 // silence that closes a phrase
const MAX_PHRASE_MS = 15000
const PARTIAL_EVERY_MS = 400
const PARTIAL_MAX_ASR_MS = 2000 // a slower ASR gets no live partials: they would only delay the final text
const BAR_EVERY_MS = 70
const BAR_STEP = 5 // px between bars
const BAR_WIDTH = 2.5

export type VoiceState = "idle" | "recording" | "finishing"

type Session = {
  mic: MicVAD
  ready: ReturnType<typeof voiceWarmup>
  queue: Promise<void> // final phrases, transcribed in speaking order
  heard: string // text of the closed phrases
  phrase: number // phrases closed so far: a partial of an older one is dropped
  busy: number // requests in flight
  timer?: ReturnType<typeof setInterval>
}

const join = (a: string, b: string) => (a && b ? `${a} ${b}` : a || b)

// Live dictation: each pause closes a phrase → ASR → text; while speaking, the open phrase shows as a partial.
// `onDone` gets the whole text when the user stops; nothing is sent by itself.
export function useDictation(onDone: (text: string) => void) {
  const [state, setState] = React.useState<VoiceState>("idle")
  const [heard, setHeard] = React.useState("")
  const [partial, setPartial] = React.useState("")
  const [loading, setLoading] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const session = React.useRef<Session | null>(null)
  const level = React.useRef(0) // loudest frame since the waveform last read it
  const asrMs = React.useRef(0) // last measured ASR time, kept between recordings

  const close = React.useCallback(() => {
    const s = session.current
    if (!s) return
    clearInterval(s.timer)
    s.mic.stop()
    session.current = null
  }, [])

  const cancel = React.useCallback(() => {
    close()
    setState("idle")
  }, [close])

  React.useEffect(() => close, [close])

  async function transcribe(s: Session, wav: Blob) {
    const ready = await s.ready
    if (ready.error) throw new Error(ready.error)
    s.busy += 1
    try {
      const r = await asrTest(wav)
      if (r.error) throw new Error(r.error)
      asrMs.current = r.asr_ms
      return r.text.trim()
    } finally {
      s.busy -= 1
    }
  }

  function fail(s: Session) {
    if (session.current === s) setError("Chưa chuyển được giọng nói thành chữ. Kiểm tra gateway rồi thử lại.")
  }

  async function start() {
    close()
    setError(null)
    setHeard("")
    setPartial("")
    setState("recording")
    const mic = new MicVAD({
      silenceMs: PAUSE_MS,
      maxSpeechMs: MAX_PHRASE_MS,
      onLevel: (v) => (level.current = Math.max(level.current, v)),
      onSpeechEnd: ({ wav }) => {
        s.phrase += 1
        s.queue = s.queue.then(async () => {
          try {
            const text = await transcribe(s, wav)
            s.heard = join(s.heard, text)
            if (session.current !== s) return
            setHeard(s.heard)
            setPartial("")
          } catch {
            fail(s)
          }
        })
      },
    })
    // The first model load takes a while: start it while the user is still speaking.
    const ready = voiceWarmup().catch(() => ({ error: "asr_unavailable" }))
    const s: Session = { mic, ready, queue: Promise.resolve(), heard: "", phrase: 0, busy: 0 }
    session.current = s
    setLoading(true)
    void ready.then(() => {
      if (session.current !== s) return
      setLoading(false)
      s.timer = setInterval(async () => {
        if (s.busy || asrMs.current > PARTIAL_MAX_ASR_MS) return
        const wav = s.mic.peek()
        if (!wav) return
        const phrase = s.phrase
        const text = await transcribe(s, wav).catch(() => "")
        if (session.current === s && s.phrase === phrase) setPartial(text)
      }, PARTIAL_EVERY_MS)
    })
    try {
      await mic.start()
    } catch {
      if (session.current !== s) return
      cancel()
      setError("Không mở được micro. Hãy cho phép trình duyệt dùng micro rồi thử lại.")
    }
  }

  async function stop() {
    const s = session.current
    if (!s) return
    s.mic.flush()
    clearInterval(s.timer)
    s.mic.stop()
    setState("finishing")
    await s.queue
    if (session.current !== s) return // cancelled meanwhile
    session.current = null
    setState("idle")
    onDone(s.heard)
  }

  return { state, heard, partial, loading, error, level, start, stop, cancel }
}

// Small level meter under the input: dots while silent, bars that grow with the voice; the newest is on the right.
export function Waveform({ level }: { level: React.RefObject<number> }) {
  const ref = React.useRef<HTMLCanvasElement>(null)

  React.useEffect(() => {
    const canvas = ref.current
    const g = canvas?.getContext("2d")
    if (!canvas || !g) return
    const bars: number[] = []
    let shown = 0
    let last = 0
    let frame = 0
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches // no scrolling: one level for all bars
    const draw = (now: number) => {
      frame = requestAnimationFrame(draw)
      if (now - last < (still ? 200 : BAR_EVERY_MS)) return
      last = now
      shown = Math.max(level.current, shown * 0.55) // fast rise, soft fall
      level.current = 0
      bars.push(shown)
      const { clientWidth: w, clientHeight: h } = canvas
      const dpr = window.devicePixelRatio || 1
      canvas.width = w * dpr
      canvas.height = h * dpr
      g.scale(dpr, dpr)
      const n = Math.floor(w / BAR_STEP)
      if (bars.length > n) bars.splice(0, bars.length - n)
      const color = getComputedStyle(canvas).color
      for (let i = 0; i < n; i++) {
        const v = still ? shown : (bars[bars.length - 1 - i] ?? 0)
        const bh = Math.max(BAR_WIDTH, Math.sqrt(v) * h)
        g.globalAlpha = v > 0.02 ? 1 : 0.4
        g.fillStyle = color
        g.beginPath()
        g.roundRect(w - (i + 1) * BAR_STEP, (h - bh) / 2, BAR_WIDTH, bh, BAR_WIDTH / 2)
        g.fill()
      }
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [level])

  return <canvas ref={ref} aria-hidden className="h-5 w-40 shrink-0 text-muted-foreground" />
}
