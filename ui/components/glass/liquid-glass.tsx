"use client"

import * as React from "react"

const MAP_SCALE = 0.5 // the displacement map is drawn at half size; the filter stretches it
const BEZEL = 20 // px from the rim where light bends
const STRENGTH = 64

// Signed distance to a rounded rect (negative inside) and the outward normal at (x, y).
function roundedRect(x: number, y: number, w: number, h: number, r: number) {
  const px = x - w / 2
  const py = y - h / 2
  const qx = Math.abs(px) - (w / 2 - r)
  const qy = Math.abs(py) - (h / 2 - r)
  const ox = Math.max(qx, 0)
  const oy = Math.max(qy, 0)
  const len = Math.hypot(ox, oy)
  const dist = len + Math.min(Math.max(qx, qy), 0) - r
  let nx = 0
  let ny = 0
  if (len > 0) {
    nx = (ox / len) * Math.sign(px)
    ny = (oy / len) * Math.sign(py)
  } else if (qx > qy) nx = Math.sign(px)
  else ny = Math.sign(py)
  return { dist, nx, ny }
}

// Displacement map of a convex bezel: neutral in the middle, bending toward the center near the rim.
function drawLensMap(w: number, h: number, radius: number, bezel: number): string {
  const cw = Math.max(1, Math.round(w * MAP_SCALE))
  const ch = Math.max(1, Math.round(h * MAP_SCALE))
  const canvas = document.createElement("canvas")
  canvas.width = cw
  canvas.height = ch
  const ctx = canvas.getContext("2d")
  if (!ctx) return ""
  const image = ctx.createImageData(cw, ch)
  for (let j = 0; j < ch; j++) {
    for (let i = 0; i < cw; i++) {
      const { dist, nx, ny } = roundedRect((i + 0.5) / MAP_SCALE, (j + 0.5) / MAP_SCALE, w, h, radius)
      const t = Math.min(1, Math.max(0, -dist / bezel)) // 0 at the rim, 1 past the bezel
      const bend = (1 - t) ** 2
      const at = (j * cw + i) * 4
      image.data[at] = Math.round(128 - nx * bend * 127)
      image.data[at + 1] = Math.round(128 - ny * bend * 127)
      image.data[at + 2] = 128
      image.data[at + 3] = 255
    }
  }
  ctx.putImageData(image, 0, 0)
  return canvas.toDataURL()
}

// Only Chromium runs an SVG filter inside backdrop-filter; elsewhere the CSS blur fallback stays.
function canRefract() {
  return /Chrom(e|ium)\//.test(navigator.userAgent) && !window.matchMedia("(prefers-reduced-transparency: reduce)").matches
}

type Lens = { w: number; h: number; map: string }

// Glass behind the content of a floating bar (parent: `isolate` + positioned + a border radius); what scrolls under it
// bends at the rim. Looks in globals.css (.liquid-glass).
export function LiquidGlass() {
  const id = `lens-${React.useId().replace(/[^a-zA-Z0-9]/g, "")}`
  const ref = React.useRef<HTMLDivElement>(null)
  const [lens, setLens] = React.useState<Lens | null>(null)

  React.useEffect(() => {
    const el = ref.current
    if (!el || !canRefract()) return
    let timer: ReturnType<typeof setTimeout> | undefined
    const draw = () => {
      const w = Math.round(el.offsetWidth)
      const h = Math.round(el.offsetHeight)
      if (!w || !h) return
      const radius = Math.min(parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0, w / 2, h / 2)
      setLens({ w, h, map: drawLensMap(w, h, radius, Math.min(BEZEL, w / 2, h / 2)) })
    }
    const observer = new ResizeObserver(() => {
      clearTimeout(timer)
      timer = setTimeout(draw, 60)
    })
    observer.observe(el)
    return () => {
      clearTimeout(timer)
      observer.disconnect()
    }
  }, [])

  return (
    <>
      <div
        ref={ref}
        aria-hidden
        className="liquid-glass pointer-events-none absolute inset-0 -z-10 rounded-[inherit]"
        style={lens ? { backdropFilter: `blur(8px) url(#${id})` } : undefined}
      />
      {lens ? (
        <svg aria-hidden className="pointer-events-none absolute size-0" colorInterpolationFilters="sRGB">
          <filter id={id} x="0" y="0" width={lens.w} height={lens.h} filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse">
            <feImage href={lens.map} x="0" y="0" width={lens.w} height={lens.h} preserveAspectRatio="none" result="map" />
            <feDisplacementMap in="SourceGraphic" in2="map" scale={STRENGTH} xChannelSelector="R" yChannelSelector="G" />
          </filter>
        </svg>
      ) : null}
    </>
  )
}
