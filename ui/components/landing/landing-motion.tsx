"use client"

import * as React from "react"

type RGB = [number, number, number]
const hex = (h: string): RGB => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB
const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v))
const smooth = (v: number) => {
  const x = clamp(v)
  return x * x * (3 - 2 * x)
}
const mix = (a: RGB, b: RGB, t: number): RGB => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]

// Bowl shape keyed by scroll (q = scrollY / innerHeight).
const KEYS = {
  q: [0, 0.03, 0.08, 0.18, 0.4, 0.66, 0.87, 1.15, 1.43, 1.8],
  tip: [0.3, 0.45, 0.65, 0.8, 0.95, 1.05, 1.05, 1.1, 1.3, 2.4],
  half: [0.34, 0.38, 0.38, 0.38, 0.38, 0.46, 0.66, 0.9, 1.6, 3.0],
  soft: [0.22, 0.26, 0.22, 0.22, 0.19, 0.16, 0.13, 0.1, 0.1, 0.1],
}
function keyed(name: "tip" | "half" | "soft", q: number) {
  const xs = KEYS.q
  const ys = KEYS[name]
  if (q <= xs[0]) return ys[0]
  for (let i = 1; i < xs.length; i++) {
    if (q <= xs[i]) return ys[i - 1] + ((ys[i] - ys[i - 1]) * (q - xs[i - 1])) / (xs[i] - xs[i - 1])
  }
  return ys[ys.length - 1]
}

const PALETTE = {
  light: { out: hex("#f6f9fc"), rim: hex("#d2daff"), core: hex("#8fd5f1"), final: hex("#1d1d1f"), accent: hex("#3f7cff"), ghost: hex("#ffffff"), hl: hex("#0071e3") },
  dark: { out: hex("#0a0f12"), rim: hex("#1b2452"), core: hex("#0d4a66"), final: hex("#f5f9fe"), accent: hex("#8fe6f4"), ghost: hex("#5c6f92"), hl: hex("#5fb2ff") },
}
const PANEL = { final: hex("#ffffff"), accent: hex("#8fe6f4"), ghost: hex("#5c6f92"), hl: hex("#8fe6f4") }

type Chars = { el: HTMLElement; hl: boolean; last: number }[]
const chars = (root: Element | null): Chars =>
  root ? [...root.querySelectorAll<HTMLElement>(".ch")].map((el) => ({ el, hl: el.hasAttribute("data-hl"), last: -1 })) : []

// Each char: invisible → blurred ghost → accent → final, staggered by index.
function paint(list: Chars, p: number, spread: number, c: { final: RGB; accent: RGB; ghost: RGB; hl: RGB }) {
  const n = list.length
  list.forEach((ch, i) => {
    const t = Math.round(clamp((p * (1 + spread) - i / n) / spread) * 200) / 200
    if (t === ch.last) return
    ch.last = t
    let o = 1
    let blur = 0
    let col: RGB
    if (t < 0.35) {
      const a = t / 0.35
      o = a
      blur = 8 - 6.5 * a
      col = c.ghost
    } else if (t < 0.7) {
      const a = (t - 0.35) / 0.35
      blur = 1.5 * (1 - a)
      col = mix(c.ghost, c.accent, a)
    } else col = mix(c.accent, ch.hl ? c.hl : c.final, (t - 0.7) / 0.3)
    ch.el.style.opacity = String(o)
    ch.el.style.color = `rgb(${col.map(Math.round).join(" ")})`
    ch.el.style.filter = blur > 0.05 ? `blur(${blur.toFixed(2)}px)` : ""
  })
}

const W = 96
const H = 60
const RND = 0.25

// Scroll-driven scenes of the landing page: bowl glow canvas, hero title intro, pinned statement,
// nav CTA, dark split headline and stage zoom. Elements are found by id inside `.landing`.
export function LandingMotion() {
  const ref = React.useRef<HTMLCanvasElement>(null)
  React.useEffect(() => {
    const canvas = ref.current
    const g = canvas?.getContext("2d")
    const root = canvas?.closest(".landing") as HTMLElement | null
    if (!canvas || !g || !root) return
    const $ = (id: string) => root.querySelector<HTMLElement>(`#${id}`)
    const h1 = chars($("ld-h1"))
    const stmtEl = $("ld-stmt")
    const stmt = chars(stmtEl)
    const h2 = chars($("ld-h2"))
    const nav = $("ld-nav")
    const row = $("ld-row")
    const stage = $("ld-stage")
    const split = $("ld-split")
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    const img = g.createImageData(W, H)
    const cur = { tip: -0.3, half: 0.3, soft: 0.1 }
    const start = performance.now()
    let frame = 0
    root.setAttribute("data-ready", "")

    const theme = () => (document.documentElement.classList.contains("dark") ? PALETTE.dark : PALETTE.light)

    const scene = (now: number) => {
      const ih = window.innerHeight
      const q = window.scrollY / ih
      const pal = theme()
      // hero title: time based
      paint(h1, still ? 1 : clamp((now - start) / 1250), 0.35, pal)
      // statement: rises into place, reveals with scroll
      if (stmtEl) {
        const s = clamp((q - 0.69) / 0.74)
        stmtEl.style.transform = still ? "" : `translateY(${(0.205 * (1 - s) ** 2 * ih).toFixed(1)}px)`
        const p = clamp((q - 0.56) / 2.03)
        paint(stmt, p, 0.16, pal)
        nav?.toggleAttribute("data-on", p > 0.4)
      }
      if (split) {
        const top = split.getBoundingClientRect().top / ih
        const p2 = clamp((0.8 - top) / 0.65)
        paint(h2, p2, 0.35, PANEL)
        row?.toggleAttribute("data-on", p2 > 0.92)
        if (stage) stage.style.transform = `scale(${(1.08 - 0.08 * clamp(1 - top)).toFixed(4)})`
      }
      return q
    }

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw)
      const q = scene(now)
      const tgt = { tip: keyed("tip", q), half: keyed("half", q), soft: keyed("soft", q) }
      const k = (now - start - 250) / 1050
      if (still) Object.assign(cur, tgt)
      else if (k < 1) {
        const e = smooth(k)
        cur.tip = -0.3 + (tgt.tip + 0.3) * e
        cur.half = 0.3 + (tgt.half - 0.3) * e
        cur.soft = 0.1 + (tgt.soft - 0.1) * e
      } else {
        cur.tip += (tgt.tip - cur.tip) * 0.12
        cur.half += (tgt.half - cur.half) * 0.12
        cur.soft += (tgt.soft - cur.soft) * 0.12
      }
      const t = still ? 0 : now
      const tip = cur.tip + (k >= 1 ? Math.sin(t * 0.00033 + 1.3) * 0.02 : 0)
      const half = cur.half + (k >= 1 ? Math.sin(t * 0.0005) * 0.015 : 0)
      const soft = cur.soft
      const aspect = window.innerWidth / window.innerHeight
      const pal = theme()
      // bowl edge polyline
      const N = 48
      const ex: number[] = []
      const ey: number[] = []
      for (let i = 0; i < N; i++) {
        const yy = -0.3 + ((tip + 0.3) * i) / (N - 1)
        ex.push(tip > 0 ? half * aspect * Math.max(0, 1 - yy / tip) ** 0.72 : 0)
        ey.push(yy)
      }
      const d = img.data
      for (let j = 0; j < H; j++) {
        const py = (j + 0.5) / H
        for (let i = 0; i < W; i++) {
          const px = Math.abs((i + 0.5) / W - 0.5) * aspect
          let best = Infinity
          for (let s = 0; s < N - 1; s++) {
            const ax = ex[s]
            const ay = ey[s]
            const bx = ex[s + 1] - ax
            const by = ey[s + 1] - ay
            const l2 = bx * bx + by * by || 1e-9
            const u = clamp(((px - ax) * bx + (py - ay) * by) / l2)
            const dx = px - ax - bx * u
            const dy = py - ay - by * u
            const dd = dx * dx + dy * dy
            if (dd < best) best = dd
          }
          const inside = tip > 0 && py < tip && px < half * aspect * Math.max(0, 1 - py / tip) ** 0.72
          const sd = (inside ? -1 : 1) * Math.sqrt(best) - RND
          const gg = tip > 0 ? 1 - smooth((sd + soft) / (2 * soft)) : 0
          const col = gg < 0.38 ? mix(pal.out, pal.rim, smooth(gg / 0.38)) : mix(pal.rim, pal.core, smooth((gg - 0.38) / 0.62))
          const at = (j * W + i) * 4
          d[at] = col[0]
          d[at + 1] = col[1]
          d[at + 2] = col[2]
          d[at + 3] = 255
        }
      }
      g.putImageData(img, 0, 0)
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [])

  return (
    <div className="ld-atmo" aria-hidden>
      <canvas ref={ref} width={W} height={H} />
    </div>
  )
}
