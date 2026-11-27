// Voice endpoints of the gateway (gateway/voice_routes.py) through the same-origin rewrite /api/gw/*.
import { ApiError } from "@/lib/api"

export type VoiceEvent =
  | { type: "transcript"; text: string; normalized?: string; asr_ms?: number; audio_s?: number; queued?: boolean; error?: string }
  | { type: "say"; text: string; kind: "agent" | "filler" | "hold" | "ack" | "pickup" | "unclear" }
  | { type: "audio"; pcm: string; sr: number }
  | { type: "tts_error"; message: string }
  | { type: "turn"; row: unknown }
  | { type: "done"; latency: VoiceLatency }
  | { type: "error"; error: string }

export type VoiceLatency = {
  asr_ms?: number
  first_audio_ms?: number
  first_content_audio_ms?: number
  ttfa_ms?: number
  ttfa_content_ms?: number
  speech_end_lag_ms?: number
}

export type VoiceHealth = {
  asr: { backend: string; model: string; device: string; loaded: boolean }
  tts: { url: string; voice: string; ok: boolean; error?: string }
}

async function call(path: string, init: RequestInit, retried = false): Promise<Response> {
  const res = await fetch(`/api/gw${path}`, init)
  if (res.ok) return res
  const body = (await res.json().catch(() => null)) as { detail?: { code?: string; message?: string } } | null
  const code = body?.detail?.code ?? "error"
  if (res.status === 401 && code === "token_expired" && !retried) {
    const r = await fetch("/api/auth/refresh", { method: "POST" })
    if (r.ok) return call(path, init, true)
  }
  throw new ApiError(res.status, code, body?.detail?.message ?? res.statusText)
}

async function* sse(res: Response): AsyncGenerator<VoiceEvent> {
  if (!res.body) throw new ApiError(502, "no_body", "gateway không trả stream")
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let at: number
    while ((at = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, at)
      buffer = buffer.slice(at + 2)
      for (const line of frame.split("\n")) if (line.startsWith("data: ")) yield JSON.parse(line.slice(6)) as VoiceEvent
    }
  }
}

const sid = (s: string) => encodeURIComponent(s)

export async function voiceHealth() {
  return (await call("/voice/health", {})).json() as Promise<VoiceHealth>
}

// Starts loading the ASR model on the gateway and waits until it is loaded (the first load can take a few minutes if downloading).
export async function voiceWarmup(timeoutMs = 600000) {
  const until = Date.now() + timeoutMs
  while (Date.now() < until) {
    const r = (await (await call("/voice/warmup", { method: "POST" })).json()) as { loaded: boolean; error: string | null }
    if (r.error) return { error: r.error }
    if (r.loaded) return { error: null }
    await new Promise((ok) => setTimeout(ok, 1500))
  }
  return { error: "asr_warmup_timeout" }
}

export async function* voicePickup(sessionId: string) {
  yield* sse(await call(`/calls/${sid(sessionId)}/voice/pickup`, { method: "POST" }))
}

export async function* voiceTurn(sessionId: string, wav: Blob, speechEndLagMs: number) {
  const res = await call(`/calls/${sid(sessionId)}/voice/turn`, {
    method: "POST",
    body: wav,
    headers: { "content-type": "audio/wav", "x-speech-end-lag-ms": String(Math.round(speechEndLagMs)) },
  })
  yield* sse(res)
}

// The customer spoke over the agent: `heard` is the agent text already played. The reply kept is stored as heard.
export async function voiceBarge(sessionId: string, heard: string) {
  const res = await call(`/calls/${sid(sessionId)}/voice/barge`, {
    method: "POST",
    body: JSON.stringify({ heard }),
    headers: { "content-type": "application/json" },
  })
  return res.json() as Promise<{ text: string | null }>
}

export async function voiceInterject(sessionId: string, wav: Blob) {
  const res = await call(`/calls/${sid(sessionId)}/voice/interject`, {
    method: "POST",
    body: wav,
    headers: { "content-type": "audio/wav" },
  })
  return res.json() as Promise<{ queued: boolean; text: string; ack: string | null }>
}
