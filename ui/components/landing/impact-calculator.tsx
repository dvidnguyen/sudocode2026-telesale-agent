"use client"

import * as React from "react"

// Measured on private_v2 (93 calls): calls handed to staff, LLM cost per call (USD).
const HANDOFF = 4 / 93
const COST_PER_CALL = 0.01305
const FTE_HOURS = 176 // assumption: 8 h × 22 days

const fmt = (v: number, digits = 0) => v.toLocaleString("vi-VN", { maximumFractionDigits: digits, minimumFractionDigits: digits })

function Slider({
  label,
  value,
  min,
  max,
  step,
  unit,
  onChange,
}: {
  label: string
  value: number
  min: number
  max: number
  step: number
  unit: string
  onChange: (v: number) => void
}) {
  const id = React.useId()
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-[14px] text-muted-foreground">
          {label}
        </label>
        <span className="text-[22px] font-light tabular-nums tracking-tight">
          {fmt(value)} <span className="text-[13px] text-muted-foreground">{unit}</span>
        </span>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-3 h-1.5 w-full cursor-pointer accent-(--link)"
      />
    </div>
  )
}

// Estimate for the visitor's own team: their inputs × the rates measured on the test set.
export function ImpactCalculator() {
  const [calls, setCalls] = React.useState(5000)
  const [minutes, setMinutes] = React.useState(6)
  const handled = calls * (1 - HANDOFF)
  const hours = (handled * minutes) / 60
  const out = [
    { v: fmt(hours), u: "giờ / tháng", l: "nhân viên không phải trực máy" },
    { v: fmt(hours / FTE_HOURS, 1), u: "người", l: "tương đương nhân viên toàn thời gian" },
    { v: fmt(calls * HANDOFF), u: "cuộc", l: "vẫn chuyển cho nhân viên xử lý" },
    { v: fmt(calls * COST_PER_CALL), u: "USD / tháng", l: "chi phí LLM của agent" },
  ]
  return (
    <div className="liquid-glass ld-glass-strong grid gap-10 rounded-[22px] p-6 md:grid-cols-[1fr_1.3fr] md:p-10">
      <div className="flex flex-col gap-8">
        <div>
          <h3 className="text-2xl font-semibold tracking-tight">Đội của bạn tiết kiệm bao nhiêu?</h3>
          <p className="mt-2 text-[15px] leading-relaxed text-muted-foreground">Kéo theo số liệu của đội. Kết quả nhân với tỉ lệ đo được trên bộ test.</p>
        </div>
        <Slider label="Cuộc gọi mỗi tháng" value={calls} min={500} max={50000} step={500} unit="cuộc" onChange={setCalls} />
        <Slider label="Phút nhân viên cho một cuộc" value={minutes} min={2} max={15} step={1} unit="phút" onChange={setMinutes} />
      </div>
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl bg-foreground/6" aria-live="polite">
        {out.map((o) => (
          <div key={o.l} className="flex flex-col justify-center bg-(--raised) p-5 md:p-6">
            <span className="text-[34px] font-light leading-none tracking-[-0.04em] tabular-nums md:text-[40px]">{o.v}</span>
            <span className="mt-1 text-[13px] font-medium">{o.u}</span>
            <span className="mt-1 text-[13px] leading-snug text-muted-foreground">{o.l}</span>
          </div>
        ))}
      </div>
      <p className="text-[12px] leading-relaxed text-muted-foreground md:col-span-2">
        Ước tính, không phải số đo thời gian thật. Giả định mỗi cuộc agent xử lý trọn là một cuộc nhân viên không phải nghe; tỉ lệ chuyển cho nhân viên lấy
        từ bộ test (4/93 cuộc); một nhân viên toàn thời gian = 176 giờ / tháng. Chi phí LLM 0,013 USD / cuộc theo giá gpt-4.1-mini, chưa tính bộ kiểm duyệt Jev;
        nhận giọng và tìm tài liệu chạy trên máy.
      </p>
    </div>
  )
}
