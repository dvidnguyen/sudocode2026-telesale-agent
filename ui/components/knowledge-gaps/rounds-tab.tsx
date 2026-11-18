"use client"

import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { FEEDBACK_REASON_LABEL, ms, pct } from "@/lib/format"
import type { C5RoundsResponse } from "@/lib/types"

function deltaText(a?: number | null, b?: number | null, suffix = "điểm %"): string {
  if (typeof a !== "number" || typeof b !== "number") return "–"
  const d = b - a
  const sign = d > 0 ? "+" : ""
  return `${sign}${d.toFixed(1)} ${suffix}`
}

export function RoundsTab({ data }: { data: C5RoundsResponse }) {
  const sortedRounds = [...data.rounds].sort((a, b) => b.id.localeCompare(a.id))
  const round0 = sortedRounds.find((r) => r.id.includes("test-v1-round0"))
  const round1 = sortedRounds.find((r) => r.id.includes("test-v1-round1"))

  return (
    <div className="flex flex-col gap-4">
      {round0 && round1 ? (
        <Card size="sm">
          <CardHeader>
            <CardTitle className="text-base">So sánh trước và sau khi bổ sung tài liệu (30 kịch bản kiểm thử)</CardTitle>
            <CardDescription>
              Đo trên cùng bộ câu hỏi cố định giữa Vòng 0 (trước bổ sung) và Vòng 1 (sau khi cập nhật tài liệu mới).
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0 rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Hoàn thành ca khó</p>
              <p className="mt-1 text-base font-semibold tabular-nums">
                {pct(round0.system.tsr_hard)} lên {pct(round1.system.tsr_hard)}
              </p>
              <Badge variant="secondary" className="mt-1">{deltaText(round0.system.tsr_hard, round1.system.tsr_hard)}</Badge>
            </div>
            <div className="min-w-0 rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Nhớ ngữ cảnh</p>
              <p className="mt-1 text-base font-semibold tabular-nums">
                {pct(round0.system.ccr)} lên {pct(round1.system.ccr)}
              </p>
              <Badge variant="secondary" className="mt-1">{deltaText(round0.system.ccr, round1.system.ccr)}</Badge>
            </div>
            <div className="min-w-0 rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Thành công chung và Sai giá</p>
              <p className="mt-1 text-base font-semibold tabular-nums">
                {pct(round1.system.tsr)} / {pct(round1.system.hr_price_promo)}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">Mục tiêu: Hoàn thành từ 70%, Sai giá tối đa 5%</p>
            </div>
            <div className="min-w-0 rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Phản hồi từ nhân viên</p>
              <p className="mt-1 text-base font-semibold tabular-nums">
                {data.ui_feedback.up} hài lòng / {data.ui_feedback.down} góp ý
              </p>
              <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                {Object.entries(data.ui_feedback.down_by_reason)
                  .slice(0, 2)
                  .map(([k, n]) => `${FEEDBACK_REASON_LABEL[k] ?? k}: ${n}`)
                  .join(", ") || "Chưa có lượt đánh dấu chưa tốt"}
              </p>
            </div>
          </CardContent>
        </Card>
      ) : (
        <Card size="sm">
          <CardHeader>
            <CardTitle className="text-base">Đánh giá trực tiếp từ người kiểm tra</CardTitle>
            <CardDescription>Tổng hợp nhận xét từng lượt từ nhân sự trên màn hình Hội thoại.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2 text-sm">
            <Badge variant="secondary">Hài lòng: {data.ui_feedback.up}</Badge>
            <Badge variant="destructive">Cần cải thiện: {data.ui_feedback.down}</Badge>
            {Object.entries(data.ui_feedback.down_by_reason).map(([k, n]) => (
              <Badge key={k} variant="outline">{FEEDBACK_REASON_LABEL[k] ?? k}: {n}</Badge>
            ))}
          </CardContent>
        </Card>
      )}

      <div className="min-w-0 overflow-x-auto rounded-lg border">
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
                      {r.feedback.comparison_eligible
                        ? "Đủ bộ câu hỏi"
                        : `Trừ ${r.feedback.restricted_scenarios_excluded ?? 0} ca riêng tư`}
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
