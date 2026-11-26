// Microphone + voice activity detection in the browser: cuts the customer's speech into utterances (16 kHz mono
// WAV) and reports when each one ended. v1 VAD = energy over an adaptive noise floor; Silero VAD / a turn model are
// on the checklist (docs/architecture/voice/voicestream/README.md). `muted` drops input while the agent's audio plays (half-duplex).

export type Utterance = { wav: Blob; durationMs: number; endedAt: number }

export type MicOptions = {
  onSpeechStart?: () => void
  onSpeechEnd: (u: Utterance) => void
  onLevel?: (level: number, speaking: boolean) => void
  silenceMs?: number // silence after speech that ends the turn
  minSpeechMs?: number // shorter bursts (cough, click) are dropped
  maxSpeechMs?: number
}

const FRAME_MS = 20
const PREROLL_MS = 300
const TARGET_SR = 16000

const WORKLET = `
class Tap extends AudioWorkletProcessor {
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]
    if (ch) this.port.postMessage(ch.slice(0))
    return true
  }
}
registerProcessor("mic-tap", Tap)
`

export class MicVAD {
  muted = false
  guarded = false // the agent is speaking and barge-in is on: only clear, sustained speech counts (echo must not)
  private ctx: AudioContext | null = null
  private stream: MediaStream | null = null
  private node: AudioWorkletNode | null = null
  private pending: number[] = []
  private frameLen = 960
  private noise = 0.005
  private speaking = false
  private voicedRun = 0
  private silentMs = 0
  private speechMs = 0
  private lastVoicedAt = 0
  private preroll: Float32Array[] = []
  private chunks: Float32Array[] = []
  private closed = false

  constructor(private opts: MicOptions) {}

  async start() {
    this.closed = false
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    })
    if (this.closed) return stream.getTracks().forEach((t) => t.stop()) // stopped while the permission prompt was open
    this.stream = stream
    this.ctx = new AudioContext()
    if (this.ctx.state === "suspended") await this.ctx.resume()
    this.frameLen = Math.round((this.ctx.sampleRate * FRAME_MS) / 1000)
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }))
    await this.ctx.audioWorklet.addModule(url)
    URL.revokeObjectURL(url)
    const source = this.ctx.createMediaStreamSource(this.stream)
    this.node = new AudioWorkletNode(this.ctx, "mic-tap")
    this.node.port.onmessage = (e: MessageEvent<Float32Array>) => this.push(e.data)
    source.connect(this.node)
    // A worklet only runs while connected towards the destination: route it through a muted gain.
    const mute = this.ctx.createGain()
    mute.gain.value = 0
    this.node.connect(mute).connect(this.ctx.destination)
  }

  /** The utterance still being spoken, as WAV (for a live transcript); null in a pause. */
  peek(): Blob | null {
    if (!this.speaking || this.silentMs >= 200 || !this.ctx) return null
    return toWav(downsample(concat(this.chunks), this.ctx.sampleRate, TARGET_SR), TARGET_SR)
  }

  /** End the current utterance now, without waiting for the silence (call before `stop()`). */
  flush() {
    if (this.speaking) this.finish()
  }

  stop() {
    this.closed = true
    this.node?.disconnect()
    this.stream?.getTracks().forEach((t) => t.stop())
    void this.ctx?.close()
    this.ctx = this.stream = this.node = null
  }

  /** Drop anything half-heard (used when the agent starts speaking). */
  reset() {
    this.speaking = false
    this.voicedRun = this.silentMs = this.speechMs = 0
    this.chunks = []
    this.preroll = []
  }

  private push(samples: Float32Array) {
    for (const s of samples) this.pending.push(s)
    while (this.pending.length >= this.frameLen) {
      this.frame(Float32Array.from(this.pending.splice(0, this.frameLen)))
    }
  }

  private frame(f: Float32Array) {
    let sum = 0
    for (const s of f) sum += s * s
    const rms = Math.sqrt(sum / f.length)
    if (this.muted) {
      this.opts.onLevel?.(0, false)
      if (this.speaking || this.chunks.length) this.reset()
      return
    }
    const threshold = this.guarded ? Math.max(this.noise * 6, 0.035) : Math.max(this.noise * 3.5, 0.012)
    const voiced = rms > threshold
    if (!this.speaking && !voiced) this.noise = this.noise * 0.97 + rms * 0.03 // follow the room's noise floor
    this.opts.onLevel?.(Math.min(1, rms / 0.15), this.speaking)

    if (!this.speaking) {
      this.preroll.push(f)
      if (this.preroll.length > PREROLL_MS / FRAME_MS) this.preroll.shift()
      this.voicedRun = voiced ? this.voicedRun + 1 : 0
      if (this.voicedRun >= (this.guarded ? 10 : 3)) {
        this.speaking = true
        this.chunks = [...this.preroll]
        this.preroll = []
        this.speechMs = this.voicedRun * FRAME_MS
        this.silentMs = 0
        this.lastVoicedAt = performance.now()
        this.opts.onSpeechStart?.()
      }
      return
    }
    this.chunks.push(f)
    this.speechMs += FRAME_MS
    if (voiced) {
      this.silentMs = 0
      this.lastVoicedAt = performance.now()
    } else {
      this.silentMs += FRAME_MS
    }
    const maxMs = this.opts.maxSpeechMs ?? 30000
    if (this.silentMs >= (this.opts.silenceMs ?? 700) || this.speechMs >= maxMs) this.finish()
  }

  private finish() {
    const voicedMs = this.speechMs - this.silentMs
    const chunks = this.chunks
    const endedAt = this.lastVoicedAt
    this.reset()
    if (voicedMs < (this.opts.minSpeechMs ?? 250) || !this.ctx) return
    const pcm = downsample(concat(chunks), this.ctx.sampleRate, TARGET_SR)
    this.opts.onSpeechEnd({ wav: toWav(pcm, TARGET_SR), durationMs: voicedMs, endedAt })
  }
}

function concat(parts: Float32Array[]) {
  const out = new Float32Array(parts.reduce((n, p) => n + p.length, 0))
  let at = 0
  for (const p of parts) {
    out.set(p, at)
    at += p.length
  }
  return out
}

function downsample(input: Float32Array, from: number, to: number) {
  if (from === to) return input
  const ratio = from / to
  const out = new Float32Array(Math.floor(input.length / ratio))
  for (let i = 0; i < out.length; i++) {
    const start = Math.floor(i * ratio)
    const end = Math.min(input.length, Math.floor((i + 1) * ratio))
    let sum = 0
    for (let j = start; j < end; j++) sum += input[j]
    out[i] = sum / Math.max(1, end - start) // box filter: enough for speech at 16 kHz
  }
  return out
}

function toWav(samples: Float32Array, sampleRate: number) {
  const buf = new ArrayBuffer(44 + samples.length * 2)
  const v = new DataView(buf)
  const str = (o: number, s: string) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)))
  str(0, "RIFF")
  v.setUint32(4, 36 + samples.length * 2, true)
  str(8, "WAVE")
  str(12, "fmt ")
  v.setUint32(16, 16, true)
  v.setUint16(20, 1, true)
  v.setUint16(22, 1, true)
  v.setUint32(24, sampleRate, true)
  v.setUint32(28, sampleRate * 2, true)
  v.setUint16(32, 2, true)
  v.setUint16(34, 16, true)
  str(36, "data")
  v.setUint32(40, samples.length * 2, true)
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  }
  return new Blob([buf], { type: "audio/wav" })
}
