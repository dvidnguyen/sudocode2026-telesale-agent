// Plays the agent's PCM16 chunks back to back as they arrive from the gateway (no gap, no overlap).
// "Playing" is tracked on the wall clock (scheduled end time), not on `onended`: that event does not fire when the
// audio device is missing or stalled, and a missed "idle" would leave the mic closed for the rest of the call.

export class PcmPlayer {
  private ctx: AudioContext | null = null
  private nextAt = 0 // AudioContext time where the next chunk starts
  private endsAt = 0 // performance.now() when the last scheduled chunk ends
  private idleTimer: number | null = null
  private sources = new Set<AudioBufferSourceNode>()
  private meter: AnalyserNode | null = null
  private frame = new Float32Array(1024)

  constructor(private onIdle?: () => void, private onStart?: () => void) {}

  /** Must be called from a user gesture (browser autoplay rules). */
  async resume() {
    this.ctx ??= new AudioContext()
    if (this.ctx.state === "suspended") await this.ctx.resume()
  }

  get playing() {
    return performance.now() < this.endsAt
  }

  /** Schedules one chunk; returns the performance.now() time at which it will be heard. */
  play(base64: string, sampleRate: number): number {
    const ctx = (this.ctx ??= new AudioContext())
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))
    const pcm = new Int16Array(bytes.buffer, 0, Math.floor(bytes.length / 2))
    if (!pcm.length) return performance.now()
    const buffer = ctx.createBuffer(1, pcm.length, sampleRate)
    const data = buffer.getChannelData(0)
    for (let i = 0; i < pcm.length; i++) data[i] = pcm[i] / 0x8000
    const src = ctx.createBufferSource()
    src.buffer = buffer
    if (!this.meter) {
      this.meter = ctx.createAnalyser()
      this.meter.fftSize = this.frame.length
      this.meter.connect(ctx.destination)
    }
    src.connect(this.meter)
    src.onended = () => this.sources.delete(src)
    const wasPlaying = this.playing
    const startAt = Math.max(ctx.currentTime + 0.03, this.nextAt)
    src.start(startAt)
    this.sources.add(src)
    this.nextAt = startAt + buffer.duration
    const now = performance.now()
    const heardAt = now + (startAt - ctx.currentTime) * 1000
    this.endsAt = now + (this.nextAt - ctx.currentTime) * 1000
    if (!wasPlaying) this.onStart?.()
    this.armIdle()
    return heardAt
  }

  private armIdle() {
    if (this.idleTimer !== null) window.clearTimeout(this.idleTimer)
    this.idleTimer = window.setTimeout(() => {
      this.idleTimer = null
      if (this.playing) return this.armIdle() // more audio was scheduled meanwhile
      this.onIdle?.()
    }, Math.max(0, this.endsAt - performance.now()) + 20)
  }

  /** 0..1 loudness of what is playing right now. */
  level() {
    if (!this.meter || !this.playing) return 0
    this.meter.getFloatTimeDomainData(this.frame)
    let sum = 0
    for (const s of this.frame) sum += s * s
    return Math.min(1, Math.sqrt(sum / this.frame.length) / 0.2)
  }

  /** performance.now() when the last scheduled chunk ends. */
  get until() {
    return this.endsAt
  }

  stop() {
    for (const s of this.sources) s.stop()
    this.sources.clear()
    this.nextAt = 0
    this.endsAt = 0
    if (this.idleTimer !== null) window.clearTimeout(this.idleTimer)
    this.idleTimer = null
  }

  close() {
    this.stop()
    void this.ctx?.close()
    this.ctx = this.meter = null
  }
}
