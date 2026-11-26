"use client"

import * as React from "react"

import type { VoiceStatus } from "@/components/voice/use-voice-call"

const SIZE = 192
const BASE = 56 // radius at rest
const POINTS = 96

// The agent as a living circle: breathes with the customer's voice while listening, circles slowly while thinking,
// trembles and swells with the loudness of its own audio while speaking.
export function VoiceOrb({ status, level, active }: { status: VoiceStatus; level: () => number; active: boolean }) {
  const ref = React.useRef<HTMLCanvasElement>(null)
  const live = React.useRef({ status, active })
  React.useEffect(() => {
    live.current = { status, active }
  }, [status, active])

  React.useEffect(() => {
    const canvas = ref.current
    const g = canvas?.getContext("2d")
    if (!canvas || !g) return
    const dpr = window.devicePixelRatio || 1
    canvas.width = canvas.height = SIZE * dpr
    g.scale(dpr, dpr)
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches // loudness shows as brightness only
    let shown = 0
    let frame = 0
    const draw = (now: number) => {
      frame = requestAnimationFrame(draw)
      const { status, active } = live.current
      const heard = active ? level() : 0
      shown += (heard - shown) * (heard > shown ? 0.4 : 0.12) // fast rise, soft fall
      const t = still ? 0 : now / 1000
      const speaking = status === "agent"
      const breath = still || !active ? 0 : Math.sin(t * 1.8) * 2
      const swell = still ? 0 : shown * (speaking ? 20 : 14)
      const tremble = still || !speaking ? 0 : 1 + shown * 11
      g.clearRect(0, 0, SIZE, SIZE)
      g.fillStyle = g.strokeStyle = getComputedStyle(canvas).color
      for (let layer = 2; layer >= 0; layer--) {
        const r = BASE + breath + swell * (1 + layer * 0.35) + layer * 9
        g.globalAlpha = (active ? [0.9, 0.24, 0.12][layer] : 0.18) * (still ? 0.5 + shown * 0.5 : 1)
        g.beginPath()
        for (let i = 0; i <= POINTS; i++) {
          const a = (i / POINTS) * Math.PI * 2
          const wave = Math.sin(a * 3 + t * 9 + layer * 2) * 0.55 + Math.sin(a * 5 - t * 13 + layer) * 0.45
          const d = r + wave * tremble * (0.5 + layer * 0.35)
          g.lineTo(SIZE / 2 + Math.cos(a) * d, SIZE / 2 + Math.sin(a) * d)
        }
        g.fill()
      }
      if (status === "thinking" && active) {
        g.globalAlpha = 0.85
        g.lineWidth = 3
        g.lineCap = "round"
        g.beginPath()
        g.arc(SIZE / 2, SIZE / 2, BASE + 24, t * 2.4, t * 2.4 + Math.PI * 0.6)
        g.stroke()
      }
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [level])

  return <canvas ref={ref} aria-hidden className="shrink-0 text-(--link)" style={{ width: SIZE, height: SIZE }} />
}
