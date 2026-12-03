"use client"

import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { FEEDBACK_REASON_LABEL, ms, pct } from "@/lib/format"
import type { C5RoundItem, C5RoundsResponse } from "@/lib/types"

const METRICS = [
  { key: "tsr", label: "Hoàn thành nhiệm vụ", higherIsBetter: true },
  { key: "tsr_hard", label: "Hoàn thành ca khó", higherIsBetter: true },
  { key: "rqr", label: "Hỏi lại", higherIsBetter: false },
  { key: "ccr", label: "Nhớ ngữ cảnh", higherIsBetter: true },
  { key: "hr_price_promo", label: "Sai giá, khuyến mãi", higherIsBetter: false },
] as const

const decimal = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 })
const signedDecimal = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1, signDisplay: "exceptZero" })

function coverage(round: C5RoundItem) {
  const total = round.n_scenarios
  const scored = round.feedback?.scored_scenarios
  if (scored != null && total != null) return `${scored}/${total} ca được chấm`
  return total != null ? `${total} ca kiểm thử` : "Chưa rõ số ca"
}

function comparison(a: number | null | undefined, b: number | null | undefined, higherIsBetter: boolean) {
  if (a == null || b == null) return { change: "—", tone: "text-muted-foreground", direction: "Thiếu số liệu" }
  const delta = Math.round((b - a) * 10) / 10
  if (delta === 0) return { change: "0 điểm %", tone: "text-muted-foreground", direction: "Không đổi" }
  const improved = (delta > 0) === higherIsBetter
  return {
    change: `${signedDecimal.format(delta)} điểm %`,
    tone: improved ? "text-success" : "text-destructive",
    direction: improved ? "Tốt hơn" : "Kém hơn",
  }
}

export function RoundsTab({ data }: { data: C5RoundsResponse }) {
  const sortedRounds = [...data.rounds].sort((a, b) => b.id.localeCompare(a.id))
  const byId = new Map(sortedRounds.map((round) => [round.id, round]))
  // Pair runs from the same set and batch, even when a newer round has no counterpart.
  const round0 = sortedRounds.find((round) => round.id.includes("test-v1-round0") &&
    byId.has(round.id.replace("test-v1-round0", "test-v1-round1")))
  const round1 = round0 && byId.get(round0.id.replace("test-v1-round0", "test-v1-round1"))
  const sameCoverage = round0 && round1 && round0.n_scenarios === round1.n_scenarios &&
    round0.feedback?.scored_scenarios === round1.feedback?.scored_scenarios

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Card size="sm" className="min-w-0">
        <CardHeader>
          <CardTitle className="text-base">Trước và sau khi bổ sung kiến thức</CardTitle>
          {round0 && round1 ? (
            <CardDescription>
              Bộ kịch bản test-v1. Vòng 0: {coverage(round0)}. Vòng 1: {coverage(round1)}.
            </CardDescription>
          ) : <CardDescription>Chưa có cặp vòng 0 và vòng 1 cùng một đợt để so sánh.</CardDescription>}
        </CardHeader>
        {round0 && round1 ? (
          <CardContent className="space-y-3 px-2 sm:px-4">
            <Table className="table-fixed text-xs sm:text-sm">
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[38%] whitespace-normal">Chỉ số</TableHead>
                  <TableHead className="w-[16%] whitespace-normal text-right">Vòng 0</TableHead>
                  <TableHead className="w-[16%] whitespace-normal text-right">Vòng 1</TableHead>
                  <TableHead className="w-[30%] whitespace-normal text-right">Thay đổi</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {METRICS.map(({ key, label, higherIsBetter }) => {
                  const before = round0.system[key]
                  const after = round1.system[key]
                  const result = comparison(before, after, higherIsBetter)
                  return (
                    <TableRow key={key}>
                      <TableCell className="font-medium whitespace-normal">{label}</TableCell>
                      <TableCell className="text-right tabular-nums">{before == null ? "—" : `${decimal.format(before)}%`}</TableCell>
                      <TableCell className="text-right tabular-nums">{after == null ? "—" : `${decimal.format(after)}%`}</TableCell>
                      <TableCell className={`text-right whitespace-normal tabular-nums ${result.tone}`}>
                        <span className="block font-medium">{result.change}</span>
                        <span className="block text-xs">{result.direction}</span>
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
            <p className="text-xs wrap-anywhere text-muted-foreground">{round0.id} → {round1.id}</p>
            {(!sameCoverage || round0.feedback?.comparison_eligible !== true || round1.feedback?.comparison_eligible !== true) ? (
              <p className="text-xs text-warning">Phạm vi chấm chưa được xác nhận đầy đủ. Các mức thay đổi chỉ mang tính tham khảo.</p>
            ) : null}
          </CardContent>
        ) : null}
      </Card>
      <details className="pane p-3 text-sm">
        <summary className="cursor-pointer font-medium">Phản hồi từ nhân viên</summary>
        <div className="mt-3 flex flex-wrap gap-2">
          <Badge variant="secondary">Hài lòng: {data.ui_feedback.up}</Badge>
          <Badge variant="outline">Cần cải thiện: {data.ui_feedback.down}</Badge>
          {Object.entries(data.ui_feedback.down_by_reason).map(([reason, count]) => (
            <Badge key={reason} variant="outline">{FEEDBACK_REASON_LABEL[reason] ?? reason}: {count}</Badge>
          ))}
        </div>
      </details>

      <div className="pane min-w-0 overflow-x-auto px-2 py-1.5">
        <Table className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead className="w-44">Đợt kiểm thử</TableHead>
              <TableHead className="w-16 text-right">Số ca</TableHead>
              <TableHead className="w-20 text-right">Đạt</TableHead>
              <TableHead className="hidden w-20 text-right md:table-cell">Ca khó</TableHead>
              <TableHead className="w-16 text-right">Hỏi lại</TableHead>
              <TableHead className="hidden w-20 text-right lg:table-cell">Ngữ cảnh</TableHead>
              <TableHead className="w-16 text-right">Sai giá</TableHead>
              <TableHead className="hidden w-20 text-right xl:table-cell">Tốc độ</TableHead>
              <TableHead className="hidden w-36 lg:table-cell">Phạm vi chấm</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sortedRounds.map((r) => (
              <TableRow key={r.id}>
                <TableCell className="max-w-0 truncate text-xs font-medium" title={r.id}>{r.id}</TableCell>
                <TableCell className="text-right tabular-nums">{r.n_scenarios ?? "–"}</TableCell>
                <TableCell className="text-right tabular-nums">{pct(r.system.tsr)}</TableCell>
                <TableCell className="hidden text-right tabular-nums md:table-cell">{pct(r.system.tsr_hard)}</TableCell>
                <TableCell className="text-right tabular-nums">{pct(r.system.rqr)}</TableCell>
                <TableCell className="hidden text-right tabular-nums lg:table-cell">{pct(r.system.ccr)}</TableCell>
                <TableCell className="text-right tabular-nums">{pct(r.system.hr_price_promo)}</TableCell>
                <TableCell className="hidden text-right tabular-nums xl:table-cell">{ms(r.system.ttft_p95_ms)}</TableCell>
                <TableCell className="hidden lg:table-cell">
                  {r.feedback ? (
                    <Badge variant={r.feedback.comparison_eligible ? "secondary" : "outline"} className="max-w-full truncate">
                      {r.feedback.comparison_eligible === true
                        ? "Đủ bộ câu hỏi"
                        : r.feedback.restricted_scenarios_excluded
                          ? `Trừ ${r.feedback.restricted_scenarios_excluded} ca riêng tư`
                          : "Chưa xác nhận phạm vi"}
                    </Badge>
                  ) : (
                    <span className="text-xs text-muted-foreground">–</span>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {data.rounds.length === 0 ? <p className="p-4 text-sm text-muted-foreground">Chưa có báo cáo kiểm thử nào.</p> : null}
      </div>
    </div>
  )
}
