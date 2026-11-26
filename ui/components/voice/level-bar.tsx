"use client"

import * as React from "react"

// Mic / agent loudness as a small bar, written straight to the DOM every frame.
export function LevelBar({ level }: { level: () => number }) {
  const ref = React.useRef<HTMLDivElement>(null)
  React.useEffect(() => {
    let frame = 0
    const draw = () => {
      frame = requestAnimationFrame(draw)
      if (ref.current) ref.current.style.width = `${Math.round(level() * 100)}%`
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [level])
  return (
    <div className="hidden h-2 w-20 overflow-hidden rounded-full bg-muted sm:block" aria-label="mức âm">
      <div ref={ref} className="h-full w-0 bg-primary transition-[width]" />
    </div>
  )
}
