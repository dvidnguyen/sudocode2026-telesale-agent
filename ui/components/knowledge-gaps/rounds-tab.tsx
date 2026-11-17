"use client"

import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { FEEDBACK_REASON_LABEL, ms, pct } from "@/lib/format"
import type { C5RoundsResponse } from "@/lib/types"

function deltaText(a?: number | null, b?: number | null, suffix = "đ%"): string {
  if (typeof a !== "number" || typeof b !== "number") return "–"
  const d = b - a
  const sign = d > 0 ? "+" : ""
  return `${sign}${d.toFixed(1)} ${suffix}`
}

export function RoundsTab({ data }: { data: C5RoundsResponse }) {
  const round0 = data.rounds.find((r) => r.id === "2026-11-16-test-v1-round0")
  const round1 = data.rounds.find((r) => r.id === "2026-11-16-test-v1-round1")

  return (
    <div className="flex flex-col gap-4">
      {round0 && round1 ? (
        <Card size="sm">
          <CardHeader>
            <CardTitle className="text-base">So sánh Round 0 → Round 1 trên tập test đóng băng (`test_v1`, 30 kịch bản)</CardTitle>
            <CardDescription>Cải tiến từ publish tài liệu chuẩn sau dev (không fine-tune model, giữ nguyên cấu hình).</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-4">
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">TSR ca khó</p>
              <p className="mt-1 text-lg font-semibold tabular-nums">
                {pct(round0.system.tsr_hard)} → {pct(round1.system.tsr_hard)}
              </p>
              <Badge variant="secondary" className="mt-1">{deltaText(round0.system.tsr_hard, round1.system.tsr_hard)}</Badge>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Repeat-Question Rate (RQR)</p>
              <p className="mt-1 text-lg font-semibold tabular-nums">
                {pct(round0.system.rqr)} → {pct(round1.system.rqr)}
              </p>
              <Badge variant="secondary" className="mt-1">{deltaText(round0.system.rqr, round1.system.rqr)}</Badge>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">TSR toàn tập · HR giá & KM</p>
              <p className="mt-1 text-lg font-semibold tabular-nums">
                {pct(round1.system.tsr)} · {pct(round1.system.hr_price_promo)}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">Ngưỡng M1: TSR ≥ 70% · HR ≤ 5%</p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Feedback UI trực tiếp (👍 / 👎)</p>
              <p className="mt-1 text-lg font-semibold tabular-nums">
                {data.ui_feedback.up} 👍 · {data.ui_feedback.down} 👎
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                {Object.entries(data.ui_feedback.down_by_reason)
                  .slice(0, 2)
                  .map(([k, n]) => `${FEEDBACK_REASON_LABEL[k] ?? k}: ${n}`)
                  .join(" · ") || "Chưa có lượt đánh dấu chưa tốt"}
              </p>
            </div>
          </CardContent>
        </Card>
      ) : (
        <Card size="sm">
          <CardHeader>
            <CardTitle className="text-base">Feedback UI trực tiếp (👍 / 👎)</CardTitle>
            <CardDescription>Tổng hợp đánh giá từng lượt từ nhân sự trên màn hình Hội thoại.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2 text-sm">
            <Badge variant="secondary">👍 Tốt: {data.ui_feedback.up}</Badge>
            <Badge variant="destructive">👎 Chưa ổn: {data.ui_feedback.down}</Badge>
            {Object.entries(data.ui_feedback.down_by_reason).map(([k, n]) => (
              <Badge key={k} variant="outline">{FEEDBACK_REASON_LABEL[k] ?? k}: {n}</Badge>
            ))}
          </CardContent>
        </Card>
      )}

      <div className="rounded-lg border">
        <Table className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead className="w-56">Lượt chạy (`eval/runs`)</TableHead>
              <TableHead className="w-16 text-right">KB</TableHead>
              <TableHead className="w-24 text-right">TSR</TableHead>
              <TableHead className="hidden w-24 text-right md:table-cell">Ca khó</TableHead>
              <TableHead className="w-20 text-right">RQR</TableHead>
              <TableHead className="hidden w-20 text-right lg:table-cell">CCR</TableHead>
              <TableHead className="w-24 text-right">HR giá·KM</TableHead>
              <TableHead className="hidden w-24 text-right xl:table-cell">TTFT p95</TableHead>
              <TableHead className="hidden w-40 lg:table-cell">C.5 Handoff / QT-06</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.rounds.map((r) => (
              <TableRow key={r.id}>
                <TableCell className="max-w-0 truncate font-mono text-xs" title={r.id}>{r.id}</TableCell>
                <TableCell className="text-right tabular-nums">{r.n_scenarios ?? "–"}</TableCell>
                <TableCell className="text-right tabular-nums">{pct(r.system.tsr)}</TableCell>
                <TableCell className="hidden text-right tabular-nums md:table-cell">{pct(r.system.tsr_hard)}</TableCell>
                <TableCell className="text-right tabular-nums">{pct(r.system.rqr)}</TableCell>
                <TableCell className="hidden text-right tabular-nums lg:table-cell">{pct(r.system.ccr)}</TableCell>
                <TableCell className="text-right tabular-nums">{pct(r.system.hr_price_promo)}</TableCell>
                <TableCell className="hidden text-right tabular-nums xl:table-cell">{ms(r.system.ttft_p95_ms)}</TableCell>
                <TableCell className="hidden lg:table-cell">
                  {r.feedback ? (
                    <Badge variant={r.feedback.comparison_eligible ? "secondary" : "outline"}>
                      {r.feedback.comparison_eligible
                        ? "đủ điều kiện compare"
                        : `loại ${r.feedback.restricted_scenarios_excluded ?? 0} ca QT-06`}
                    </Badge>
                  ) : (
                    <span className="text-xs text-muted-foreground">–</span>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {data.rounds.length === 0 ? <p className="p-4 text-sm text-muted-foreground">Chưa có báo cáo `report.json` nào trong `eval/runs/`.</p> : null}
      </div>
    </div>
  )
}
