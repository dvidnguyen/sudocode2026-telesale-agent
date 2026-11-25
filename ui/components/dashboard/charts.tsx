"use client"

import { ArrowDown, ArrowUp } from "lucide-react"
import * as React from "react"

import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"

// Interactive charts of the Dashboard, plain SVG / CSS (no chart library). Dataviz spec: thin bars with a 4px rounded
// data end, 2px surface gaps, hairline grid, one y-axis, legend for ≥ 2 series, a tooltip that lists every series
// (pointer and arrow keys), and a table view so no value depends on hover or color.
// Marks grow from zero on mount, one after another; `motion-safe:` keeps them still with prefers-reduced-motion.

const GROW = "motion-safe:transition-[width,height,stroke-dasharray,opacity,transform] motion-safe:duration-[900ms] motion-safe:ease-[cubic-bezier(0.22,1,0.36,1)]"

// The card around a chart slides in first (.stagger in globals.css).
const CARD_WAIT_MS = 380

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

// A number that counts up from zero once; screen readers get the final text.
export function CountUp({ value, format = (v) => String(Math.round(v)) }: { value: number; format?: (v: number) => string }) {
  const [shown, setShown] = React.useState(0)
  React.useEffect(() => {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    let frame = 0
    const start = performance.now()
    const tick = (now: number) => {
      const t = still ? 1 : Math.min(1, Math.max(0, now - start) / 1100)
      setShown(value * (1 - (1 - t) ** 4))
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [value])
  return (
    <>
      <span aria-hidden>{format(shown)}</span>
      <span className="sr-only">{format(value)}</span>
    </>
  )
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
      className="pointer-events-none absolute top-1 z-10 pane min-w-40 px-3 py-2 text-xs text-popover-foreground backdrop-blur-xl transition-[left,right] duration-200"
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

type DayBarsProps = {
  labels: string[] // short x labels ("18/11")
  titles: string[] // tooltip / table titles ("18/11/2026")
  series: (Series & { values: number[] })[]
  height?: number
  unit?: string
}

// Stacked columns per day, growing from the baseline one after another; hover or arrow keys read one day.
export function DayBars({ labels, titles, series, height = 240, unit = "cuộc" }: DayBarsProps) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const mounted = useMounted()
  const [idx, setIdx] = React.useState<number | null>(null)
  const [asTable, setAsTable] = React.useState(false)
  const n = labels.length
  const totals = labels.map((_, i) => series.reduce((sum, s) => sum + (s.values[i] ?? 0), 0))
  const max = niceMax(Math.max(0, ...totals))
  const padL = 28, padB = 24, padT = 10
  const plotW = Math.max(0, width - padL), plotH = height - padT - padB
  const band = n ? plotW / n : 0
  const barW = Math.max(3, Math.min(24, band * 0.62))
  const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(plotW / 52))))
  const step = Math.min(40, 500 / Math.max(1, n)) // stagger: the whole row starts within half a second

  function onMove(e: React.PointerEvent<HTMLDivElement>) {
    const x = e.clientX - e.currentTarget.getBoundingClientRect().left - padL
    setIdx(x < 0 || !band ? null : Math.min(n - 1, Math.floor(x / band)))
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
        <div
          ref={ref}
          role="img"
          tabIndex={0}
          aria-label={`Biểu đồ ${unit} theo ngày; dùng phím mũi tên trái phải để xem từng ngày`}
          className="relative touch-pan-y rounded-md outline-none"
          style={{ height }}
          onPointerMove={onMove}
          onPointerLeave={() => setIdx(null)}
          onKeyDown={onKey}
          onBlur={() => setIdx(null)}
        >
          {width > 0 ? (
            <>
              {[0, max / 2, max].map((t) => (
                <div key={t} className="absolute right-0 flex items-center" style={{ left: 0, top: padT + plotH - (t / max) * plotH }}>
                  <span className="absolute -translate-y-1/2 text-right text-[10px] tabular-nums text-muted-foreground" style={{ width: padL - 8 }}>{t}</span>
                  <span className="h-px flex-1" style={{ marginLeft: padL, background: t === 0 ? "var(--viz-axis)" : "var(--viz-grid)" }} />
                </div>
              ))}
              {labels.map((l, i) => {
                const stack = series.filter((s) => (s.values[i] ?? 0) > 0)
                return (
                  <React.Fragment key={titles[i]}>
                    <span
                      aria-hidden
                      className="absolute rounded-lg bg-foreground/5 transition-opacity duration-200"
                      style={{ left: padL + band * i + 1, width: band - 2, top: padT - 4, height: plotH + 4, opacity: idx === i ? 1 : 0 }}
                    />
                    <div
                      aria-hidden
                      className={`absolute flex origin-bottom flex-col-reverse gap-0.5 ${GROW}`}
                      style={{
                        left: padL + band * i + (band - barW) / 2,
                        width: barW,
                        bottom: padB,
                        height: mounted ? (totals[i] / max) * plotH : 0,
                        opacity: idx === null || idx === i ? 1 : 0.45,
                        transitionDelay: idx === null ? `${CARD_WAIT_MS + i * step}ms` : "0ms",
                      }}
                    >
                      {stack.map((s, k) => (
                        <span key={s.key} className="min-h-0.5" style={{ flex: s.values[i], background: s.color, borderRadius: k === stack.length - 1 ? "4px 4px 0 0" : 0 }} />
                      ))}
                    </div>
                    {(i % every === 0 && n - 1 - i >= every) || i === n - 1 ? (
                      <span className="absolute -translate-x-1/2 text-[10px] text-muted-foreground" style={{ left: padL + band * (i + 0.5), bottom: 2 }}>{l}</span>
                    ) : null}
                  </React.Fragment>
                )
              })}
            </>
          ) : null}
          {idx !== null && width > 0 ? (
            <Tooltip x={padL + band * (idx + 0.5)} width={width}>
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

// One whole split into parts: the bar sweeps open part by part, each part named with its number under it.
export function SegmentedBar({ slices, active, onActive, format = (v) => String(v) }: {
  slices: Slice[]
  active: string | null
  onActive: (key: string | null) => void
  format?: (v: number) => string
}) {
  const mounted = useMounted()
  const parts = slices.filter((s) => s.value > 0)
  const sum = parts.reduce((n, s) => n + s.value, 0)
  if (!sum) return <p className="text-sm text-muted-foreground">Chưa có dữ liệu.</p>
  return (
    <div className="flex flex-col gap-4">
      <div className="flex h-7 gap-0.5" aria-hidden>
        {parts.map((s, i) => (
          <span
            key={s.key}
            className="min-w-1.5 overflow-hidden rounded-md"
            style={{ flex: s.value }}
            onPointerEnter={() => onActive(s.key)}
            onPointerLeave={() => onActive(null)}
          >
            <span
              className={`block h-full origin-left ${GROW}`}
              style={{ background: s.color, transform: `scaleX(${mounted ? 1 : 0})`, opacity: active && active !== s.key ? 0.35 : 1, transitionDelay: active ? "0ms" : `${i * 140}ms` }}
            />
          </span>
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-7 gap-y-3">
        {parts.map((s) => (
          <li
            key={s.key}
            className="flex flex-col gap-0.5 transition-opacity"
            style={{ opacity: active && active !== s.key ? 0.45 : 1 }}
            onPointerEnter={() => onActive(s.key)}
            onPointerLeave={() => onActive(null)}
          >
            <span className="text-lg font-semibold">
              {format(s.value)} <span className="text-xs font-normal text-muted-foreground">{Math.round((100 * s.value) / sum)}%</span>
            </span>
            <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <span aria-hidden className="size-2 rounded-full" style={{ background: s.color }} />
              {s.label}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

// Share of one whole as a ring that sweeps to its value; the number in the middle counts along.
export function Ring({ value, color, size = 84, label }: { value: number | null; color: string; size?: number; label: string }) {
  const mounted = useMounted()
  const stroke = 10, radius = (size - stroke) / 2, c = 2 * Math.PI * radius
  const share = Math.min(100, Math.max(0, value ?? 0)) / 100
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${value === null ? "chưa có số" : `${Math.round(value)}%`}`}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke={`color-mix(in srgb, ${color} 16%, transparent)`} strokeWidth={stroke} />
        {share > 0 ? (
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={color}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={`${mounted ? share * c : 0} ${c}`}
            className="motion-safe:transition-[stroke-dasharray] motion-safe:delay-200 motion-safe:duration-[1200ms] motion-safe:ease-[cubic-bezier(0.22,1,0.36,1)]"
          />
        ) : null}
      </svg>
      <span aria-hidden className="absolute inset-0 flex items-center justify-center text-sm font-semibold">
        {value === null ? "–" : <CountUp value={value} format={(v) => `${Math.round(v)}%`} />}
      </span>
    </div>
  )
}

// Calendar of the window: one cell per day, darker = more calls (one hue). Cells pop in day by day.
export function HeatCalendar({ days, unit = "cuộc" }: { days: { date: string; value: number }[]; unit?: string }) {
  const mounted = useMounted()
  const [active, setActive] = React.useState<number | null>(null)
  if (!days.length) return null
  const max = Math.max(1, ...days.map((d) => d.value))
  const lead = (new Date(`${days[0].date}T00:00:00`).getDay() + 6) % 7 // Monday first
  const shown = active === null ? null : days[active]
  return (
    <div className="flex flex-col gap-2.5">
      <div className="grid grid-cols-7 gap-1.5" onPointerLeave={() => setActive(null)}>
        {["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((d) => (
          <span key={d} aria-hidden className="text-center text-[10px] text-muted-foreground">{d}</span>
        ))}
        {Array.from({ length: lead }, (_, i) => <span key={`x${i}`} aria-hidden />)}
        {days.map((d, i) => {
          const level = d.value ? Math.max(1, Math.ceil((4 * d.value) / max)) : 0
          return (
            <button
              key={d.date}
              type="button"
              aria-label={`${d.date.split("-").reverse().join("/")}: ${d.value} ${unit}`}
              onPointerEnter={() => setActive(i)}
              onFocus={() => setActive(i)}
              onBlur={() => setActive(null)}
              className={`aspect-[1.35] rounded-md ${GROW} hover:scale-110`}
              style={{
                background: level ? `color-mix(in srgb, var(--viz-1) ${[0, 30, 52, 76, 100][level]}%, transparent)` : "color-mix(in srgb, var(--foreground) 6%, transparent)",
                opacity: mounted ? 1 : 0,
                transform: mounted ? undefined : "scale(0.4)",
                transitionDelay: active === null ? `${CARD_WAIT_MS + i * 18}ms` : "0ms",
              }}
            />
          )
        })}
      </div>
      <p className="text-xs text-muted-foreground" aria-live="polite">
        {shown ? `${shown.date.split("-").reverse().join("/")} · ${shown.value} ${unit}` : `Ngày nhiều nhất: ${max} ${unit}`}
      </p>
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
              className="cursor-pointer motion-safe:transition-[stroke-dasharray,stroke-width,opacity] motion-safe:duration-1000 motion-safe:ease-[cubic-bezier(0.22,1,0.36,1)]"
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
      {rows.map((r, i) => {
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
            <div className="h-1.5 overflow-hidden rounded-full bg-foreground/6">
              <div
                className={`h-full rounded-full ${GROW}`}
                style={{ width: mounted ? `${Math.max(share, r.value ? 1.5 : 0)}%` : 0, background: r.color, transitionDelay: `${i * 80}ms` }}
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
      <div className="relative h-1.5 rounded-full bg-foreground/6">
        <div
          className={`h-full rounded-full ${GROW}`}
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
  if (now === null || before === null) return <span className="w-fit rounded-full bg-foreground/5 px-2 py-0.5 text-xs text-muted-foreground">–</span>
  const diff = points ? now - before : before === 0 ? null : (100 * (now - before)) / before
  if (diff === null || Math.abs(diff) < 0.05) return <span className="w-fit rounded-full bg-foreground/5 px-2 py-0.5 text-xs text-muted-foreground" title="so với kỳ trước">–</span>
  const up = diff > 0
  const good = up === (goodWhen === "up")
  const Icon = up ? ArrowUp : ArrowDown
  return (
    <span
      title="so với kỳ trước"
      className={`inline-flex w-fit items-center gap-0.5 rounded-full px-2 py-0.5 text-xs font-medium tabular-nums ${good ? "bg-success/15 text-success" : "bg-destructive/10 text-destructive"}`}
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
                    className={`h-full rounded-r-full ${GROW}`}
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
