"use client"

import * as React from "react"

// Marks [data-reveal] descendants with data-shown once they scroll into view (one-shot).
// Hiding only starts once this runs (data-reveal-root), and nodes added later (RSC refresh, HMR) are picked up too.
export function RevealRoot({ children }: { children: React.ReactNode }) {
  const ref = React.useRef<HTMLDivElement>(null)
  React.useEffect(() => {
    const root = ref.current
    if (!root) return
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue
          e.target.setAttribute("data-shown", "")
          io.unobserve(e.target)
        }
      },
      { rootMargin: "0px 0px -4% 0px" },
    )
    const scan = () => root.querySelectorAll("[data-reveal]:not([data-shown])").forEach((el) => io.observe(el))
    scan()
    const mo = new MutationObserver(scan)
    mo.observe(root, { childList: true, subtree: true })
    root.setAttribute("data-reveal-root", "")
    return () => {
      io.disconnect()
      mo.disconnect()
    }
  }, [])
  return <div ref={ref}>{children}</div>
}

// Number that counts up from 0 when it first becomes visible. decimals: digits after the comma (vi-VN).
export function CountOnView({ value, decimals = 0, suffix = "" }: { value: number; decimals?: number; suffix?: string }) {
  const ref = React.useRef<HTMLSpanElement>(null)
  const [shown, setShown] = React.useState(0)
  React.useEffect(() => {
    const el = ref.current
    if (!el) return
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    let frame = 0
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return
      io.disconnect()
      const start = performance.now()
      const tick = (now: number) => {
        const t = still ? 1 : Math.min(1, (now - start) / 1600)
        setShown(value * (1 - (1 - t) ** 4))
        if (t < 1) frame = requestAnimationFrame(tick)
      }
      frame = requestAnimationFrame(tick)
    })
    io.observe(el)
    return () => {
      io.disconnect()
      cancelAnimationFrame(frame)
    }
  }, [value])
  const fmt = (v: number) =>
    v.toLocaleString("vi-VN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix
  return (
    <span ref={ref} className="tabular-nums">
      <span aria-hidden>{fmt(shown)}</span>
      <span className="sr-only">{fmt(value)}</span>
    </span>
  )
}
