"use client"

import { ArrowDown, ArrowUp } from "lucide-react"
import * as React from "react"

import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"

// Interactive charts of the Dashboard, plain SVG / CSS (no chart library). Dataviz spec: 2px lines with a ~15% area
// wash, ≥ 8px markers with a 2px surface ring, hairline grid, one y-axis, legend for ≥ 2 series, a crosshair tooltip
// that lists every series (pointer and arrow keys), and a table view so no value depends on hover or color.
// Animations are CSS transitions under `motion-safe:` (off with prefers-reduced-motion).

export type Series = { key: string; label: string; color: string }

// Width of an element that may unmount and remount (table ↔ chart toggle): a callback ref re-observes each new node.
function useWidth<T extends HTMLElement>(): [(el: T | null) => void, number] {
  const [el, setEl] = React.useState<T | null>(null)
  const [width, setWidth] = React.useState(0)
  React.useLayoutEffect(() => {
    if (!el) return
    const ro = new ResizeObserver(([e]) => {
      const w = Math.round(e.contentRect.width)
      if (w > 0) setWidth(w) // a detached node reports 0: keep the last real width
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [el])
  return [setEl, width]
}

// True one frame after mount, so widths / arcs can transition from 0.
function useMounted(): boolean {
  const [on, setOn] = React.useState(false)
  React.useEffect(() => {
    const id = requestAnimationFrame(() => setOn(true))
    return () => cancelAnimationFrame(id)
  }, [])
  return on
}

function niceMax(v: number): number {
  if (v <= 4) return 4
  const step = Math.pow(10, Math.floor(Math.log10(v)))
  for (const m of [1, 2, 2.5, 5, 10]) if (m * step >= v) return m * step
  return 10 * step
}

// Monotone cubic (as d3.curveMonotoneX): smooth, never overshoots below zero between points.
function monotonePath(pts: [number, number][]): string {
  const n = pts.length
  if (n === 0) return ""
  if (n === 1) return `M${pts[0][0]},${pts[0][1]}`
  const h: number[] = [], s: number[] = []
  for (let i = 0; i < n - 1; i++) {
    h.push(pts[i + 1][0] - pts[i][0])
    s.push((pts[i + 1][1] - pts[i][1]) / (h[i] || 1))
  }
  const t: number[] = new Array(n).fill(0)
  for (let i = 1; i < n - 1; i++) {
    if (s[i - 1] * s[i] <= 0) continue
    const p = (s[i - 1] * h[i] + s[i] * h[i - 1]) / (h[i - 1] + h[i])
    t[i] = (Math.sign(s[i - 1]) + Math.sign(s[i])) * Math.min(Math.abs(s[i - 1]), Math.abs(s[i]), 0.5 * Math.abs(p))
  }
  t[0] = n > 2 ? (3 * s[0] - t[1]) / 2 : s[0]
  t[n - 1] = n > 2 ? (3 * s[n - 2] - t[n - 2]) / 2 : s[n - 2]
  let d = `M${pts[0][0]},${pts[0][1]}`
  for (let i = 0; i < n - 1; i++) {
    const dx = h[i] / 3
    d += `C${pts[i][0] + dx},${pts[i][1] + t[i] * dx} ${pts[i + 1][0] - dx},${pts[i + 1][1] - t[i + 1] * dx} ${pts[i + 1][0]},${pts[i + 1][1]}`
  }
  return d
}

export function Legend({ series, extra }: { series: Series[]; extra?: React.ReactNode }) {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {series.map((s) => (
        <li key={s.key} className="flex items-center gap-1.5">
          <span aria-hidden className="size-2 rounded-full" style={{ background: s.color }} />
          {s.label}
        </li>
      ))}
      {extra ? <li>{extra}</li> : null}
    </ul>
  )
}

function Tooltip({ x, width, children }: { x: number; width: number; children: React.ReactNode }) {
  const flip = x > width - 180
  return (
    <div
      role="tooltip"
      className="pointer-events-none absolute top-1 z-10 min-w-40 rounded-lg border bg-popover/95 px-3 py-2 text-xs text-popover-foreground shadow-lg backdrop-blur-sm"
      style={flip ? { right: width - x + 12 } : { left: x + 12 }}
    >
      {children}
    </div>
  )
}

function TooltipRow({ color, label, value, strong }: { color?: string; label: string; value: React.ReactNode; strong?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4 py-0.5">
      <span className="flex items-center gap-1.5 text-muted-foreground">
        {color ? <span aria-hidden className="h-0.5 w-3 rounded-full" style={{ background: color }} /> : null}
        {label}
      </span>
      <span className={strong ? "font-semibold tabular-nums" : "font-medium tabular-nums"}>{value}</span>
    </div>
  )
}

type AreaProps = {
  labels: string[] // short x labels ("18/11")
  titles: string[] // tooltip / table titles ("18/11/2026")
  series: (Series & { values: number[] })[]
  height?: number
  unit?: string
}

// Smooth lines with an area wash per series, crosshair + tooltip listing every series and the total.
export function AreaChart({ labels, titles, series, height = 240, unit = "cuộc" }: AreaProps) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const [idx, setIdx] = React.useState<number | null>(null)
  const [asTable, setAsTable] = React.useState(false)
  const gid = React.useId().replace(/:/g, "")
  const n = labels.length
  const totals = labels.map((_, i) => series.reduce((sum, s) => sum + (s.values[i] ?? 0), 0))
  const max = niceMax(Math.max(0, ...series.flatMap((s) => s.values)))
  const padL = 28, padR = 8, padT = 10, padB = 24
  const plotW = Math.max(0, width - padL - padR), plotH = height - padT - padB
  const x = (i: number) => padL + (n > 1 ? (i / (n - 1)) * plotW : plotW / 2)
  const y = (v: number) => padT + plotH - (v / max) * plotH
  const ticks = [0, max / 2, max]
  const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(plotW / 64))))

  function onMove(e: React.PointerEvent<SVGSVGElement>) {
    const r = e.currentTarget.getBoundingClientRect()
    const i = n > 1 ? Math.round(((e.clientX - r.left - padL) / plotW) * (n - 1)) : 0
    setIdx(Math.min(n - 1, Math.max(0, i)))
  }
  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowRight") setIdx((i) => Math.min(n - 1, (i ?? -1) + 1))
    else if (e.key === "ArrowLeft") setIdx((i) => Math.max(0, (i ?? n) - 1))
    else if (e.key === "Escape") setIdx(null)
    else return
    e.preventDefault()
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Legend series={series} />
        <button type="button" className="text-xs text-muted-foreground underline-offset-4 hover:underline" onClick={() => setAsTable((v) => !v)}>
          {asTable ? "Xem biểu đồ" : "Xem bảng"}
        </button>
      </div>
      {asTable ? (
        <Table className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead>Ngày</TableHead>
              {series.map((s) => <TableHead key={s.key} className="text-right">{s.label}</TableHead>)}
              <TableHead className="text-right">Tổng</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {titles.map((t, i) => (
              <TableRow key={t}>
                <TableCell>{t}</TableCell>
                {series.map((s) => <TableCell key={s.key} className="text-right tabular-nums">{s.values[i] ?? 0}</TableCell>)}
                <TableCell className="text-right font-medium tabular-nums">{totals[i]}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <div ref={ref} className="relative">
          {width > 0 ? (
            <svg
              width={width}
              height={height}
              role="img"
              aria-label={`Biểu đồ ${unit} theo ngày; dùng phím mũi tên trái phải để xem từng ngày`}
              tabIndex={0}
              className="block touch-none rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
              onPointerMove={onMove}
              onPointerLeave={() => setIdx(null)}
              onKeyDown={onKey}
              onBlur={() => setIdx(null)}
            >
              <defs>
                {series.map((s) => (
                  <linearGradient key={s.key} id={`${gid}-${s.key}`} x1="0" x2="0" y1="0" y2="1">
                    <stop offset="0%" stopColor={s.color} stopOpacity={0.22} />
                    <stop offset="100%" stopColor={s.color} stopOpacity={0} />
                  </linearGradient>
                ))}
              </defs>
              {ticks.map((t) => (
                <g key={t}>
                  <line x1={padL} x2={width - padR} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--viz-axis)" : "var(--viz-grid)"} strokeWidth={1} />
                  <text x={padL - 6} y={y(t)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[10px] tabular-nums">{t}</text>
                </g>
              ))}
              {labels.map((l, i) => (i % every === 0 || i === n - 1) && (n - 1 - i >= every || i === n - 1) ? (
                <text key={l + i} x={x(i)} y={height - 6} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"} className="fill-muted-foreground text-[10px]">{l}</text>
              ) : null)}
              {series.map((s) => {
                const pts = s.values.map((v, i) => [x(i), y(v)] as [number, number])
                const line = monotonePath(pts)
                return (
                  <g key={s.key}>
                    <path d={`${line}L${x(n - 1)},${y(0)}L${x(0)},${y(0)}Z`} fill={`url(#${gid}-${s.key})`} />
                    <path d={line} fill="none" stroke={s.color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
                  </g>
                )
              })}
              {idx !== null ? (
                <g>
                  <line x1={x(idx)} x2={x(idx)} y1={padT} y2={padT + plotH} stroke="var(--viz-axis)" strokeWidth={1} />
                  {series.map((s) => (
                    <circle key={s.key} cx={x(idx)} cy={y(s.values[idx] ?? 0)} r={4.5} fill={s.color} stroke="var(--card)" strokeWidth={2} />
                  ))}
                </g>
              ) : null}
            </svg>
          ) : (
            <div style={{ height }} />
          )}
          {idx !== null && width > 0 ? (
            <Tooltip x={x(idx)} width={width}>
              <div className="mb-1 font-medium">{titles[idx]}</div>
              {series.map((s) => <TooltipRow key={s.key} color={s.color} label={s.label} value={s.values[idx] ?? 0} />)}
              {series.length > 1 ? (
                <div className="mt-1 border-t pt-1"><TooltipRow label="Tổng" value={`${totals[idx]} ${unit}`} strong /></div>
              ) : null}
            </Tooltip>
          ) : null}
        </div>
      )}
    </div>
  )
}

export type Slice = { key: string; label: string; value: number; color: string; hint?: string }

// Ring with a 2px surface gap between slices; the hovered slice (here or in its BarList) drives the center.
export function Donut({ slices, total, label, active, onActive, size = 132 }: {
  slices: Slice[]
  total: number
  label: string
  active: string | null
  onActive: (key: string | null) => void
  size?: number
}) {
  const mounted = useMounted()
  const stroke = 12, r = (size - stroke) / 2 - 4, c = 2 * Math.PI * r
  const sum = slices.reduce((n, s) => n + s.value, 0)
  const gap = slices.filter((s) => s.value > 0).length > 1 ? 3 : 0
  let offset = 0
  const hovered = slices.find((s) => s.key === active)
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--viz-grid)" strokeWidth={stroke} />
        {sum > 0 && slices.map((s) => {
          const len = (s.value / sum) * c
          const dash = Math.max(0, len - gap)
          const el = (
            <circle
              key={s.key}
              cx={size / 2}
              cy={size / 2}
              r={r}
              fill="none"
              stroke={s.color}
              strokeWidth={active === s.key ? stroke + 4 : stroke}
              strokeLinecap="butt"
              strokeDasharray={`${mounted ? dash : 0} ${c}`}
              strokeDashoffset={-offset}
              className="cursor-pointer motion-safe:transition-[stroke-dasharray,stroke-width,opacity] motion-safe:duration-700 motion-safe:ease-out"
              style={{ opacity: active && active !== s.key ? 0.3 : 1 }}
              onPointerEnter={() => onActive(s.key)}
              onPointerLeave={() => onActive(null)}
            />
          )
          offset += len
          return s.value > 0 ? el : null
        })}
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="text-2xl font-semibold tabular-nums">{hovered ? hovered.value : total}</span>
        <span className="max-w-[70%] truncate text-[11px] text-muted-foreground">{hovered ? hovered.label : label}</span>
      </div>
    </div>
  )
}

// Rows of dot · label · value · share, with a track bar; hover highlights the row (and its Donut slice).
export function BarList({ rows, total, active, onActive, format = (v) => String(v), showShare = true }: {
  rows: Slice[]
  total?: number
  active?: string | null
  onActive?: (key: string | null) => void
  format?: (v: number) => string
  showShare?: boolean
}) {
  const mounted = useMounted()
  const sum = total ?? rows.reduce((n, r) => n + r.value, 0)
  if (!rows.length) return <p className="text-sm text-muted-foreground">Chưa có dữ liệu.</p>
  return (
    <ul className="flex min-w-0 flex-1 flex-col gap-3">
      {rows.map((r) => {
        const share = sum ? (100 * r.value) / sum : 0
        return (
          <li
            key={r.key}
            tabIndex={onActive ? 0 : undefined}
            title={r.hint}
            className="flex flex-col gap-1.5 rounded-md outline-none transition-opacity focus-visible:ring-2 focus-visible:ring-ring/40"
            style={{ opacity: active && active !== r.key ? 0.45 : 1 }}
            onPointerEnter={() => onActive?.(r.key)}
            onPointerLeave={() => onActive?.(null)}
            onFocus={() => onActive?.(r.key)}
            onBlur={() => onActive?.(null)}
          >
            <div className="flex items-center justify-between gap-3 text-sm">
              <span className="flex min-w-0 items-center gap-2">
                <span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: r.color }} />
                <span className="truncate">{r.label}</span>
              </span>
              <span className="shrink-0 tabular-nums">
                <span className="font-semibold">{format(r.value)}</span>
                {showShare ? <span className="ml-1.5 text-xs text-muted-foreground">{Math.round(share)}%</span> : null}
              </span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full motion-safe:transition-[width] motion-safe:duration-700 motion-safe:ease-out"
                style={{ width: mounted ? `${Math.max(share, r.value ? 1.5 : 0)}%` : 0, background: r.color }}
              />
            </div>
          </li>
        )
      })}
    </ul>
  )
}

// One measurement against a scale with its threshold marked (latency p50 / p95 vs the đề's ceiling).
export function Meter({ label, value, scale, threshold, format }: {
  label: string
  value: number | null
  scale: number
  threshold?: number
  format: (v: number | null) => string
}) {
  const mounted = useMounted()
  const over = threshold !== undefined && value !== null && value > threshold
  const w = value === null || !scale ? 0 : Math.min(100, (100 * value) / scale)
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-3 text-sm">
        <span className="flex min-w-0 items-center gap-2">
          <span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: over ? "var(--viz-critical)" : "var(--viz-bar)" }} />
          <span className="truncate">{label}</span>
        </span>
        <span className="shrink-0 font-semibold tabular-nums">
          {format(value)}
          {over ? <span className="ml-1.5 text-xs font-normal text-destructive">vượt ngưỡng</span> : null}
        </span>
      </div>
      <div className="relative h-1.5 rounded-full bg-muted">
        <div
          className="h-full rounded-full motion-safe:transition-[width] motion-safe:duration-700 motion-safe:ease-out"
          style={{ width: mounted ? `${w}%` : 0, background: over ? "var(--viz-critical)" : "var(--viz-bar)" }}
        />
        {threshold !== undefined && scale ? (
          <span
            aria-hidden
            title={`Ngưỡng ${format(threshold)}`}
            className="absolute -top-1 h-3.5 w-0.5 rounded-full bg-foreground/50"
            style={{ left: `${Math.min(100, (100 * threshold) / scale)}%` }}
          />
        ) : null}
      </div>
    </div>
  )
}

// Change against the previous window; `goodWhen` says which direction is good (the badge carries an arrow too).
export function Delta({ now, before, goodWhen = "up", points = false }: { now: number | null; before: number | null; goodWhen?: "up" | "down"; points?: boolean }) {
  if (now === null || before === null) return <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">–</span>
  const diff = points ? now - before : before === 0 ? null : (100 * (now - before)) / before
  if (diff === null || Math.abs(diff) < 0.05) return <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground" title="so với kỳ trước">–</span>
  const up = diff > 0
  const good = up === (goodWhen === "up")
  const Icon = up ? ArrowUp : ArrowDown
  return (
    <span
      title="so với kỳ trước"
      className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-xs font-medium tabular-nums ${good ? "bg-success/15 text-success" : "bg-destructive/10 text-destructive"}`}
    >
      <Icon aria-hidden className="size-3" />
      {Math.abs(diff).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}{points ? " điểm" : "%"}
    </span>
  )
}

export type Pair = { key: string; label: string; baseline: number | null; system: number | null; format: (v: number | null) => string; better: "up" | "down"; note?: string }

// System vs baseline per metric on a shared 0–max scale per row; hover a row for both numbers and the change.
export function PairedBars({ rows, labels = { baseline: "Baseline (không bộ nhớ)", system: "Hệ thống" } }: { rows: Pair[]; labels?: { baseline: string; system: string } }) {
  const mounted = useMounted()
  const [active, setActive] = React.useState<string | null>(null)
  return (
    <div className="flex flex-col gap-4">
      <Legend series={[{ key: "b", label: labels.baseline, color: "var(--viz-other)" }, { key: "s", label: labels.system, color: "var(--viz-1)" }]} />
      <ul className="flex flex-col gap-4">
        {rows.map((r) => {
          const scale = Math.max(r.baseline ?? 0, r.system ?? 0) || 1
          const better = r.baseline !== null && r.system !== null && (r.better === "up" ? r.system > r.baseline : r.system < r.baseline)
          const same = r.baseline !== null && r.system !== null && Math.abs(r.system - r.baseline) <= 0.02 * scale // within 2%
          return (
            <li
              key={r.key}
              tabIndex={0}
              className="relative flex flex-col gap-1.5 rounded-md outline-none transition-opacity focus-visible:ring-2 focus-visible:ring-ring/40"
              style={{ opacity: active && active !== r.key ? 0.5 : 1 }}
              onPointerEnter={() => setActive(r.key)}
              onPointerLeave={() => setActive(null)}
              onFocus={() => setActive(r.key)}
              onBlur={() => setActive(null)}
            >
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="truncate">{r.label}</span>
                <span className="shrink-0 tabular-nums">
                  <span className="text-muted-foreground">{r.format(r.baseline)}</span>
                  <span className="mx-1.5 text-muted-foreground">→</span>
                  <span className="font-semibold">{r.format(r.system)}</span>
                  {same ? <span className="ml-2 text-xs text-muted-foreground">ngang nhau</span> : null}
                  {r.baseline !== null && r.system !== null && !same ? (
                    <span className={`ml-2 inline-flex items-center text-xs ${better ? "text-success" : "text-destructive"}`}>
                      {r.system > r.baseline ? <ArrowUp aria-hidden className="size-3" /> : <ArrowDown aria-hidden className="size-3" />}
                      {better ? "tốt hơn" : "kém hơn"}
                    </span>
                  ) : null}
                </span>
              </div>
              {[{ v: r.baseline, color: "var(--viz-other)" }, { v: r.system, color: "var(--viz-1)" }].map((b, i) => (
                <div key={i} className="h-2 overflow-hidden rounded-r-full">
                  <div
                    className="h-full rounded-r-full motion-safe:transition-[width] motion-safe:duration-700 motion-safe:ease-out"
                    style={{ width: mounted && b.v !== null ? `${Math.max((100 * b.v) / scale, b.v ? 1 : 0)}%` : 0, background: b.color }}
                  />
                </div>
              ))}
              {active === r.key && r.note ? <p className="text-xs text-muted-foreground">{r.note}</p> : null}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
