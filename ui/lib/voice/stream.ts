// Microphone streamed to the gateway (WS /calls/{id}/voice/stream): the server cuts the turns (core/voice/stream:
// DFN3 + Silero + endpointer) and sends turn events back. No VAD here. The browser keeps echo cancellation but not its
// noise suppression / gain control: the server's L0 does that (docs/architecture/voice/voicestream/phan-tang.md, Q2).

import type { VoiceEvent } from "@/lib/voice/api"
import { request } from "@/lib/api"

export type StreamEvent =
  | { type: "speech_start"; at_s: number }
  | { type: "maybe_end"; at_s: number }
  | { type: "turn_start"; turn: number; lag_ms: number }
  | { type: "turn_end"; turn: number }
  | { type: "interject"; queued: boolean; text: string; ack: string | null }
  | { type: "error"; error: string; turn?: number }
  | (VoiceEvent & { turn: number })

export type ServerMicOptions = {
  onEvent: (e: StreamEvent) => void
  onLevel?: (level: number) => void
  onClose?: (code: number) => void
}

const TARGET_SR = 16000
const FRAME = 320 // 20 ms at 16 kHz

const WORKLET = `
class Tap extends AudioWorkletProcessor {
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]
    if (ch) this.port.postMessage(ch.slice(0))
    return true
  }
}
registerProcessor("mic-stream-tap", Tap)
`

export function streamUrl(sessionId: string) {
  const proto = window.location.protocol === "https:" ? "wss" : "ws"
  return `${proto}://${window.location.host}/api/gw/calls/${encodeURIComponent(sessionId)}/voice/stream?sr=${TARGET_SR}`
}

export class ServerMic {
  guarded = false // kept for the hook's shared interface; the server decides what speech is
  private _muted = false
  private ws: WebSocket | null = null
  private ctx: AudioContext | null = null
  private stream: MediaStream | null = null
  private node: AudioWorkletNode | null = null
  private pending: number[] = []
  private out: number[] = []
  private ratio = 3
  private closed = false

  constructor(private sessionId: string, private opts: ServerMicOptions) {}

  get muted() {
    return this._muted
  }

  // Muted = nothing is sent (half-duplex while the agent speaks). Reopening tells the server to drop half-heard audio.
  set muted(v: boolean) {
    if (this._muted && !v) this.reset()
    this._muted = v
  }

  async start() {
    this.closed = false
    let socketUrl = streamUrl(this.sessionId)
    if (process.env.NEXT_PUBLIC_VOICE_TRANSPORT === "agentcore") {
      const response = await request(`/calls/${encodeURIComponent(this.sessionId)}/voice/ws-url`, {
        method: "POST", cache: "no-store",
      })
      const signed = await response.json()
      if (typeof signed.url !== "string" || new URL(signed.url).protocol !== "wss:") {
        throw new Error("URL âm thanh không hợp lệ")
      }
      socketUrl = signed.url
    }
    if (this.closed) return
    const ws = new WebSocket(socketUrl)
    this.ws = ws
    ws.binaryType = "arraybuffer"
    ws.onmessage = (e: MessageEvent<string>) => this.opts.onEvent(JSON.parse(e.data) as StreamEvent)
    ws.onclose = (e) => this.opts.onClose?.(e.code)
    await new Promise<void>((ok, fail) => {
      ws.onopen = () => ok()
      ws.onerror = () => fail(new Error("Không nối được WebSocket voice của gateway"))
    })
    if (this.closed) return
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
    })
    if (this.closed) return stream.getTracks().forEach((t) => t.stop())
    this.stream = stream
    this.ctx = new AudioContext()
    if (this.ctx.state === "suspended") await this.ctx.resume()
    this.ratio = this.ctx.sampleRate / TARGET_SR
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }))
    await this.ctx.audioWorklet.addModule(url)
    URL.revokeObjectURL(url)
    const source = this.ctx.createMediaStreamSource(stream)
    this.node = new AudioWorkletNode(this.ctx, "mic-stream-tap")
    this.node.port.onmessage = (e: MessageEvent<Float32Array>) => this.push(e.data)
    source.connect(this.node)
    const mute = this.ctx.createGain()
    mute.gain.value = 0
    this.node.connect(mute).connect(this.ctx.destination)
  }

  /** Drop anything half-heard on the server (the agent started / stopped speaking). */
  reset() {
    this.out = []
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type: "reset" }))
  }

  stop() {
    this.closed = true
    this.node?.disconnect()
    this.stream?.getTracks().forEach((t) => t.stop())
    void this.ctx?.close()
    this.ws?.close()
    this.ctx = this.stream = this.node = this.ws = null
  }

  private push(samples: Float32Array) {
    let sum = 0
    for (const s of samples) sum += s * s
    this.opts.onLevel?.(this._muted ? 0 : Math.min(1, Math.sqrt(sum / samples.length) / 0.15))
    if (this._muted) return
    for (const s of samples) this.pending.push(s)
    // box-filter downsample to 16 kHz (enough for speech), then send 20 ms PCM16 frames
    const n = Math.floor(this.pending.length / this.ratio)
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i * this.ratio)
      const b = Math.floor((i + 1) * this.ratio)
      let acc = 0
      for (let j = a; j < b; j++) acc += this.pending[j]
      this.out.push(acc / Math.max(1, b - a))
    }
    this.pending = this.pending.slice(Math.floor(n * this.ratio))
    while (this.out.length >= FRAME) {
      const f = this.out.splice(0, FRAME)
      const pcm = new Int16Array(FRAME)
      for (let i = 0; i < FRAME; i++) {
        const s = Math.max(-1, Math.min(1, f[i]))
        pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff
      }
      if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(pcm.buffer)
    }
  }
}
