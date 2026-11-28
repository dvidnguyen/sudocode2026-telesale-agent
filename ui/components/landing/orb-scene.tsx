"use client"

import * as React from "react"

// Demo lines the orb "speaks" in turn (sample customer, not real data).
const LINES = [
  "Dạ chị Lan, đôi giày màu be size 38 chị đặt hôm trước đang trên đường giao ạ.",
  "Lần này em giữ đúng size 38 như lần trước cho chị nhé?",
  "Dạ, em đã hẹn gọi lại chị lúc 10 giờ sáng mai ạ.",
]
const LISTEN_S = 1.8 // pause between lines: the customer's turn

type Word = { text: string; start: number; end: number; amp: number }
// Per-word timing: Vietnamese is roughly one syllable per word; longer words and commas take longer.
function timeline(line: string): { words: Word[]; total: number } {
  let t = 0
  const words = line.split(" ").map((text, n) => {
    const dur = 0.17 + 0.04 * text.length
    const w = { text, start: t, end: t + dur, amp: 0.7 + 0.3 * Math.abs(Math.sin(n * 2.3 + text.length)) }
    t += dur + (/[,.?]$/.test(text) ? 0.22 : 0.03)
    return w
  })
  return { words, total: t }
}
const TIMELINES = LINES.map(timeline)

// Glass orb; with `canvas` it carries the live blob, otherwise (the mirror copy) a static core.
function OrbBody({ canvas }: { canvas?: React.Ref<HTMLCanvasElement> }) {
  return (
    <div className="orb">
      {canvas && <div className="orb-halo" />}
      <div className="orb-body">
        {canvas ? (
          <canvas ref={canvas} className="orb-depth orb-blob" style={{ "--depth": 26 } as React.CSSProperties} />
        ) : (
          <div className="orb-core" />
        )}
        <div className="orb-iris" />
        <div className="orb-depth orb-spec" style={{ "--depth": -14 } as React.CSSProperties} />
      </div>
    </div>
  )
}

const BLOBS = 3

// Hero scene: the orb speaks demo lines (a soft blob swells with each word, captions follow),
// tilts toward the pointer and lifts as the page scrolls. Writes --mx / --my / --sy / --lv on the root.
export function OrbScene({ className = "left-1/2 top-[13%] md:left-[58%]" }: { className?: string }) {
  const ref = React.useRef<HTMLDivElement>(null)
  const canvasRef = React.useRef<HTMLCanvasElement>(null)
  const [cue, setCue] = React.useState({ line: 0, word: -1, speaking: true })

  React.useEffect(() => {
    const el = ref.current
    const canvas = canvasRef.current
    const g = canvas?.getContext("2d")
    if (!el || !canvas || !g) return
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    const target = { x: 0, y: 0 }
    const now = { x: 0, y: 0 }
    let frame = 0
    let level = 0
    let colors: string[] = []
    let n = 0
    let last = { line: -1, word: -2, speaking: false }
    const t0 = performance.now()
    const onMove = (e: PointerEvent) => {
      target.x = (e.clientX / window.innerWidth) * 2 - 1
      target.y = (e.clientY / window.innerHeight) * 2 - 1
    }
    const size = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = Math.round(canvas.clientWidth * dpr)
      canvas.height = Math.round(canvas.clientHeight * dpr)
    }
    size()
    const ro = new ResizeObserver(size)
    ro.observe(canvas)

    // Where the demo is at time s: which line, which word, and the loudness right now.
    const cycle = TIMELINES.reduce((sum, tl) => sum + tl.total + LISTEN_S, 0)
    const at = (s: number) => {
      let t = s % cycle
      for (let line = 0; line < TIMELINES.length; line++) {
        const tl = TIMELINES[line]
        if (t < tl.total) {
          const word = tl.words.findIndex((w) => t < w.end)
          const w = tl.words[word]
          const u = w && t >= w.start ? (t - w.start) / (w.end - w.start) : 0
          return { line, word, speaking: true, lv: w ? w.amp * Math.sin(Math.PI * u) ** 0.6 : 0 }
        }
        t -= tl.total
        if (t < LISTEN_S) return { line, word: tl.words.length, speaking: false, lv: 0 }
        t -= LISTEN_S
      }
      return { line: 0, word: -1, speaking: true, lv: 0 }
    }

    const tick = (ms: number) => {
      frame = requestAnimationFrame(tick)
      const s = (ms - t0) / 1000
      if (!still) {
        now.x += (target.x - now.x) * 0.06
        now.y += (target.y - now.y) * 0.06
        el.style.setProperty("--mx", now.x.toFixed(4))
        el.style.setProperty("--my", now.y.toFixed(4))
        el.style.setProperty("--sy", String(Math.min(window.scrollY, 900)))
      }
      const state = still ? { line: 0, word: TIMELINES[0].words.length, speaking: true, lv: 0.4 } : at(s)
      if (state.line !== last.line || state.word !== last.word || state.speaking !== last.speaking) {
        last = state
        setCue({ line: state.line, word: state.word, speaking: state.speaking })
      }
      level += (state.lv - level) * (state.lv > level ? 0.35 : 0.12) // fast attack, soft release
      el.style.setProperty("--lv", level.toFixed(3))

      if (n++ % 30 === 0) {
        const css = getComputedStyle(canvas)
        colors = ["--orb-a", "--orb-b", "--orb-c"].map((v) => css.getPropertyValue(v).trim())
      }
      const W = canvas.width
      const H = canvas.height
      const R = Math.min(W, H) / 2
      const t = still ? 0 : s
      g.clearRect(0, 0, W, H)
      g.globalAlpha = 0.72
      for (let b = 0; b < BLOBS; b++) {
        const cx = W / 2 + Math.cos(t * 0.5 + b * 2.1) * R * 0.1
        const cy = H / 2 + Math.sin(t * 0.43 + b * 1.7) * R * 0.1
        const base = R * (0.42 + 0.06 * b) * (1 + level * 0.32) + (still ? 0 : Math.sin(t * 1.4 + b) * R * 0.015)
        const wob = 0.035 + level * 0.13
        g.fillStyle = colors[b] || "#b8a4ff"
        g.beginPath()
        for (let k = 0; k <= 72; k++) {
          const a = (k / 72) * Math.PI * 2
          const r =
            base *
            (1 +
              wob * Math.sin(a * 3 + t * (1.6 + b * 0.4) + b) * 0.6 +
              wob * Math.sin(a * 5 - t * (2.3 + b * 0.3)) * 0.4 +
              level * 0.05 * Math.sin(a * 7 + t * 9))
          const x = cx + Math.cos(a) * r
          const y = cy + Math.sin(a) * r
          if (k === 0) g.moveTo(x, y)
          else g.lineTo(x, y)
        }
        g.closePath()
        g.fill()
      }
    }
    window.addEventListener("pointermove", onMove, { passive: true })
    frame = requestAnimationFrame(tick)
    return () => {
      window.removeEventListener("pointermove", onMove)
      cancelAnimationFrame(frame)
      ro.disconnect()
    }
  }, [])

  const words = TIMELINES[cue.line].words
  return (
    <div ref={ref} className="orb-scene pointer-events-none absolute inset-0 overflow-hidden">
      <div className={`absolute -translate-x-1/2 ${className}`}>
        <div aria-hidden className="orb-lift">
          <div className="orb-tilt orb-voice">
            <OrbBody canvas={canvasRef} />
          </div>
        </div>
        {/* waterline: soft reflection */}
        <div aria-hidden className="relative">
          <div className="water-sheen" />
          <div className="orb-sink">
            <div className="orb-reflect">
              <div className="orb-tilt">
                <OrbBody />
              </div>
            </div>
          </div>
        </div>
        {/* live caption of what the orb is saying */}
        <div className="ld-caption liquid-glass hidden md:block" aria-live="off">
          <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
            <span className={`ld-caption-dot ${cue.speaking ? "" : "is-idle"}`} />
            {cue.speaking ? "Alomi đang nói" : "Đang nghe khách…"}
          </p>
          <p className="mt-1.5 text-[14px] leading-snug">
            {words.map((w, k) => (
              <span key={`${cue.line}-${k}`} className={k <= cue.word ? "ld-said" : "ld-unsaid"}>
                {w.text}{" "}
              </span>
            ))}
          </p>
        </div>
      </div>
    </div>
  )
}
