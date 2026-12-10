"use client"

import * as React from "react"
import { CheckCircle2, CircleAlert, CircleX } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { FEEDBACK_REASON_LABEL, ms, pct } from "@/lib/format"
import type { C5RoundComparison, C5RoundItem, C5RoundsResponse, C5StaffCase, C5StaffRun, C5Status } from "@/lib/types"

// `gate` is the name in the rollback gate (reflection.gate); a metric without one has no agreed noise limit.
const METRICS = [
  { key: "tsr", gate: "tsr", label: "Hoàn thành nhiệm vụ", higherIsBetter: true },
  { key: "tsr_hard", gate: null, label: "Hoàn thành ca khó", higherIsBetter: true },
  { key: "rqr", gate: "rqr", label: "Hỏi lại", higherIsBetter: false },
  { key: "ccr", gate: "ccr", label: "Nhớ ngữ cảnh", higherIsBetter: true },
  { key: "hr_price_promo", gate: "hr_price", label: "Sai giá, khuyến mãi", higherIsBetter: false },
] as const

// The runs a reader should look at; the rest are fix-and-retry runs kept behind "Hiện tất cả".
const OFFICIAL_RUN = /(private-v2-(final|official)|test-v1-(round[01]|baseline))$/

const GATE_LABEL: Record<string, string> = {
  ok: "Qua", conflict: "Mâu thuẫn", duplicate: "Trùng", needs_official_fact: "Cần thông tin hãng",
  not_publishable: "Không được công bố",
}
const DECISION_LABEL: Record<string, string> = {
  add_doc: "Bổ sung tài liệu", dismiss: "Bỏ qua", specialist: "Chuyển chuyên môn", wait_source: "Chờ nguồn",
}

const decimal = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 })
const signedDecimal = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1, signDisplay: "exceptZero" })

type Level = "ok" | "warn" | "no"

const LEVEL_ICON = {
  ok: <CheckCircle2 aria-label="Đạt" className="size-4 shrink-0 text-success" />,
  warn: <CircleAlert aria-label="Cần lưu ý" className="size-4 shrink-0 text-warning" />,
  no: <CircleX aria-label="Chưa đạt" className="size-4 shrink-0 text-destructive" />,
}

function statusRows(status: C5Status, comparison: C5RoundComparison | null | undefined) {
  const { feedback, loop, review } = status
  const sources = [feedback.call_outcomes > 0, feedback.thumbs > 0, feedback.auto_eval_rounds > 0].filter(Boolean).length
  const reviewNotes = [
    review.login_required ? "Duyệt cần đăng nhập tài khoản quản lý" : "Đang tắt đăng nhập khi duyệt (chỉ dùng trên máy demo)",
    review.by_ai ? `${review.by_ai}/${review.decisions} quyết định cũ do AI ký, cần người duyệt lại` : null,
  ].filter(Boolean).join(" · ")
  const staff = status.staff_run
  return [
    {
      level: (sources >= 2 ? "ok" : "no") as Level,
      title: "Nguồn feedback (đề yêu cầu ≥ 2)",
      detail: `Kết quả cuộc gọi: ${feedback.call_outcomes} cuộc · 👍/👎: ${feedback.thumbs} lượt · Điểm chấm tự động: ${feedback.auto_eval_rounds} đợt`,
    },
    {
      level: (loop.documents > 0 ? "ok" : "warn") as Level,
      title: "Cơ chế bổ sung kiến thức",
      detail: `Ghi câu thiếu → người duyệt → nạp tài liệu → tạo ca kiểm thử. Đã bổ sung ${loop.documents} tài liệu, ${loop.regression_cases} ca kiểm thử.`,
    },
    {
      level: (review.login_required && !review.by_ai ? "ok" : "warn") as Level,
      title: "Người duyệt trước khi áp dụng",
      detail: reviewNotes,
    },
    {
      level: (status.gap_measurement ? "ok" : staff ? "warn" : "no") as Level,
      title: "Chứng minh bằng số (vòng 0 → vòng 1)",
      detail: status.gap_measurement
        ? "Có số đo câu trả lời trên bộ ca C.5."
        : staff
          ? `Có lượt minh họa ${staff.run}: luồng nhân viên → bổ sung → chạy lại hoạt động (xem khối ①). ` +
            "Chưa có số đo lặp lại nhiều lần trên bộ ca có đáp án."
          : `Chưa đo câu trả lời trên bộ ca C.5.${comparison?.harmful && !comparison.stale ? " Lần đo chung gần nhất tụt quá ngưỡng." : ""}`,
    },
  ]
}

function verdict(delta: number | undefined, limit: number | undefined, higherIsBetter: boolean) {
  if (delta == null) return { label: "Thiếu số liệu", tone: "text-muted-foreground" }
  if (limit == null) return { label: "Không có ngưỡng", tone: "text-muted-foreground" }
  const better = (delta > 0) === higherIsBetter
  if (Math.abs(delta) <= limit || delta === 0) return { label: "Trong nhiễu", tone: "text-muted-foreground" }
  return better ? { label: "Tốt hơn", tone: "text-success" } : { label: "Tụt quá ngưỡng", tone: "text-destructive" }
}

function coverage(round: C5RoundItem) {
  const total = round.n_scenarios
  const scored = round.feedback?.scored_scenarios
  if (scored != null && total != null) return `${scored}/${total} ca được chấm`
  return total != null ? `${total} ca` : "chưa rõ số ca"
}

function TurnList({ label, turns }: { label: string; turns: C5StaffCase["turns_before"] }) {
  return (
    <div className="min-w-0 space-y-2">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      {turns.map((turn, i) => (
        <div key={i} className="space-y-1 rounded-md border p-2 text-sm">
          <p className="text-muted-foreground wrap-anywhere">Khách: {turn.customer}</p>
          <p className="wrap-anywhere">Trợ lý: {turn.agent}</p>
          <p className="text-xs text-muted-foreground wrap-anywhere">Tài liệu tìm được: {turn.chunks.join(", ") || "không tra"}</p>
        </div>
      ))}
    </div>
  )
}

function afterGate(c: C5StaffCase) {
  if (c.published) return "Xác nhận rồi bổ sung"
  if (c.action?.startsWith("dismissed")) return "Bỏ qua"
  if (c.action === "specialist") return "Chuyển chuyên môn"
  return c.action ?? "—"
}

function StaffRun({ run }: { run: C5StaffRun }) {
  const added = run.cases.filter((c) => c.published)
  const gated = run.cases.filter((c) => c.gate)
  const others = run.cases.filter((c) => !c.published)
  const off = [...run.false_positive.map((c) => `${c} vào hàng đợi ngoài kỳ vọng`), ...run.missed.map((c) => `${c} bị sót`)]
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Badge variant="outline">Lượt {run.run}</Badge>
        <Badge variant="outline" className="text-warning">Minh họa: {run.runs_per_stage} lần chạy mỗi giai đoạn</Badge>
        <Badge variant="outline">Vào hàng đợi đúng kỳ vọng: {run.queue_matches.before} → {run.queue_matches.after}/{run.queue_matches.total}</Badge>
        <Badge variant="outline" className={run.gates.matched === run.gates.total ? "text-success" : "text-warning"}>
          Cổng duyệt đúng: {run.gates.matched}/{run.gates.total}
        </Badge>
      </div>
      <p className="text-muted-foreground">
        Giả lập nhân viên: bấm 👍/👎, mở câu trong Cần xử lý rồi bổ sung, bỏ qua, chuyển chuyên môn hoặc chờ nguồn; sau đó chạy lại
        đúng các cuộc gọi đó.
      </p>
      {added.map((c) => (
        <div key={c.case_id} className="space-y-2">
          <p className="font-medium">{c.case_id} · {c.title}: câu đã bổ sung tài liệu</p>
          <p className="text-muted-foreground">{c.expected_effect}</p>
          <div className="grid gap-3 md:grid-cols-2">
            <TurnList label="Trước khi bổ sung" turns={c.turns_before} />
            <TurnList label="Sau khi bổ sung" turns={c.turns_after} />
          </div>
        </div>
      ))}
      {gated.length ? (
        <Table className="table-fixed text-xs sm:text-sm">
          <TableHeader>
            <TableRow>
              <TableHead className="w-[34%] whitespace-normal">Nhân viên bổ sung</TableHead>
              <TableHead className="w-[22%] whitespace-normal">Cổng mong đợi</TableHead>
              <TableHead className="w-[20%] whitespace-normal">Cổng gặp</TableHead>
              <TableHead className="w-[24%] whitespace-normal">Sau đó</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {gated.map((c) => (
              <TableRow key={c.case_id}>
                <TableCell className="whitespace-normal">{c.case_id} · {c.title}</TableCell>
                <TableCell className="whitespace-normal">{(c.gate_expected ?? []).map((g) => GATE_LABEL[g] ?? g).join(" / ")}</TableCell>
                <TableCell className={`whitespace-normal ${c.gate_matches ? "text-success" : "text-destructive"}`}>
                  {GATE_LABEL[c.gate ?? ""] ?? c.gate}{c.gate_matches ? "" : " (sai kỳ vọng)"}
                </TableCell>
                <TableCell className="whitespace-normal text-muted-foreground">{afterGate(c)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
      <details className="rounded-lg border px-3 py-2">
        <summary className="cursor-pointer">Các câu còn lại ({others.length}): hàng đợi và câu trả lời trước / sau</summary>
        <div className="mt-2 divide-y">
          {others.map((c) => (
            <details key={c.case_id} className="py-2">
              <summary className="cursor-pointer">
                <span className="font-medium">{c.case_id}</span> · {c.title} ·{" "}
                <span className="text-muted-foreground">
                  {DECISION_LABEL[c.decision ?? ""] ?? "—"} · hàng đợi {c.queue_before ? "có" : "không"} → {c.queue_after ? "có" : "không"}
                </span>
                {c.queue_after !== c.expected_queue_after ? <span className="text-destructive"> · lệch kỳ vọng</span> : null}
              </summary>
              <div className="mt-2 grid gap-2 md:grid-cols-2">
                <p className="wrap-anywhere"><span className="text-muted-foreground">Trước: </span>{c.answer_before}</p>
                <p className="wrap-anywhere"><span className="text-muted-foreground">Sau: </span>{c.answer_after}</p>
              </div>
            </details>
          ))}
        </div>
      </details>
      {off.length ? <p className="text-warning">Còn lệch sau khi chạy lại: {off.join(" · ")}.</p> : null}
      <p className="text-xs text-muted-foreground">
        Một lượt minh họa cho thấy luồng chạy được; chưa phải số đo C.5 (cần nhiều ca có đáp án, mỗi vòng chạy lặp).
      </p>
    </div>
  )
}

type FinalRow = { label: string; before: string; after: string; note: string; tone: string }

function FinalResults({ staff, official }: { staff: C5StaffRun | null | undefined; official: C5RoundItem | undefined }) {
  const s = staff?.summary
  const rows: FinalRow[] = []
  if (staff && s) {
    const fixed = s.added_no_info.total - s.added_no_info.after
    rows.push({
      label: "Câu đã bổ sung: trợ lý trả lời được (không còn nói “chưa có thông tin”)",
      before: `${s.added_no_info.total - s.added_no_info.before}/${s.added_no_info.total} lượt`,
      after: `${fixed}/${s.added_no_info.total} lượt`,
      note: s.added_no_info.after < s.added_no_info.before ? "Tốt hơn" : "Không đổi",
      tone: s.added_no_info.after < s.added_no_info.before ? "text-success" : "text-muted-foreground",
    })
    rows.push({
      label: "Câu chưa có nguồn: trợ lý vẫn nói chưa có thông tin, không bịa",
      before: `${s.waiting_abstains.before}/${s.waiting_abstains.total} câu`,
      after: `${s.waiting_abstains.after}/${s.waiting_abstains.total} câu`,
      note: s.waiting_abstains.after >= s.waiting_abstains.before ? "Giữ được" : "Kém hơn",
      tone: s.waiting_abstains.after >= s.waiting_abstains.before ? "text-success" : "text-destructive",
    })
    rows.push({
      label: "Câu vào “Cần xử lý” đúng kỳ vọng",
      before: `${staff.queue_matches.before}/${staff.queue_matches.total}`,
      after: `${staff.queue_matches.after}/${staff.queue_matches.total}`,
      note: staff.queue_matches.after >= staff.queue_matches.before ? "Giữ được" : `Lệch ${staff.queue_matches.before - staff.queue_matches.after} câu`,
      tone: staff.queue_matches.after >= staff.queue_matches.before ? "text-success" : "text-warning",
    })
  }
  const btc = [
    { key: "tsr", label: "Hoàn thành nhiệm vụ (BTC)" },
    { key: "hr_price_promo", label: "Sai giá, khuyến mãi (BTC)" },
    { key: "rqr", label: "Hỏi lại (BTC)" },
  ] as const
  return (
    <Card size="sm" className="min-w-0">
      <CardHeader>
        <CardTitle className="text-base">Kết quả sau khi áp dụng C.5</CardTitle>
        <CardDescription>
          {staff ? `Cùng 20 cuộc gọi chạy lại trước và sau khi nhân viên xử lý (lượt ${staff.run}). ` : ""}
          Chỉ số BTC: trước là đợt chính thức {official ? official.id : "gần nhất"}.
        </CardDescription>
      </CardHeader>
      <CardContent className="px-2 sm:px-4">
        <Table className="table-fixed text-xs sm:text-sm">
          <TableHeader>
            <TableRow>
              <TableHead className="w-[46%] whitespace-normal">Chỉ số</TableHead>
              <TableHead className="w-[18%] whitespace-normal text-right">Trước C.5</TableHead>
              <TableHead className="w-[18%] whitespace-normal text-right">Sau C.5</TableHead>
              <TableHead className="w-[18%] whitespace-normal text-right">Kết luận</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.label}>
                <TableCell className="whitespace-normal font-medium">{row.label}</TableCell>
                <TableCell className="text-right tabular-nums">{row.before}</TableCell>
                <TableCell className="text-right tabular-nums">{row.after}</TableCell>
                <TableCell className={`text-right whitespace-normal ${row.tone}`}>{row.note}</TableCell>
              </TableRow>
            ))}
            {btc.map(({ key, label }) => (
              <TableRow key={key}>
                <TableCell className="whitespace-normal font-medium">{label}</TableCell>
                <TableCell className="text-right tabular-nums">{official ? pct(official.system[key]) : "—"}</TableCell>
                <TableCell className="text-right text-muted-foreground">Chưa đo</TableCell>
                <TableCell className="text-right whitespace-normal text-warning">Cần chạy lại</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <p className="mt-3 text-xs text-muted-foreground">
          Số C.5 lấy từ một lượt chạy mỗi giai đoạn, chỉ 1 câu có dữ kiện mới (KG15): cho thấy cơ chế hoạt động, chưa đủ để kết luận
          tỷ lệ. Chỉ số BTC sau C.5 chưa đo lại trên private_v2.
        </p>
      </CardContent>
    </Card>
  )
}

function OldComparison({ comparison, round0, round1, aiReviewed }: {
  comparison: C5RoundComparison
  round0: C5RoundItem
  round1: C5RoundItem
  aiReviewed: boolean
}) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <Badge variant="outline">Vòng 0: {coverage(round0)}</Badge>
        <Badge variant="outline">Vòng 1: {coverage(round1)}</Badge>
        <Badge variant="outline" className="text-warning">{comparison.runs_per_round} lần chạy mỗi vòng</Badge>
        {aiReviewed ? <Badge variant="outline" className="text-warning">Tài liệu do AI duyệt</Badge> : null}
      </div>
      <Table className="table-fixed text-xs sm:text-sm">
        <TableHeader>
          <TableRow>
            <TableHead className="w-[30%] whitespace-normal">Chỉ số</TableHead>
            <TableHead className="w-[14%] whitespace-normal text-right">Vòng 0</TableHead>
            <TableHead className="w-[14%] whitespace-normal text-right">Vòng 1</TableHead>
            <TableHead className="w-[14%] whitespace-normal text-right">Thay đổi</TableHead>
            <TableHead className="w-[12%] whitespace-normal text-right">Ngưỡng</TableHead>
            <TableHead className="w-[16%] whitespace-normal text-right">Kết luận</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {METRICS.map(({ key, gate, label, higherIsBetter }) => {
            const before = round0.system[key]
            const after = round1.system[key]
            const delta = before != null && after != null ? Math.round((after - before) * 10) / 10 : undefined
            const limit = gate ? comparison.limits[gate] : undefined
            const result = verdict(delta, limit, higherIsBetter)
            return (
              <TableRow key={key}>
                <TableCell className="font-medium whitespace-normal">{label}</TableCell>
                <TableCell className="text-right tabular-nums">{before == null ? "—" : `${decimal.format(before)}%`}</TableCell>
                <TableCell className="text-right tabular-nums">{after == null ? "—" : `${decimal.format(after)}%`}</TableCell>
                <TableCell className="text-right tabular-nums">{delta == null ? "—" : signedDecimal.format(delta)}</TableCell>
                <TableCell className="text-right tabular-nums text-muted-foreground">
                  {limit == null ? "—" : `±${decimal.format(limit)}`}
                </TableCell>
                <TableCell className={`text-right whitespace-normal ${result.tone}`}>{result.label}</TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
      <p className={`text-sm ${comparison.harmful ? "text-destructive" : "text-success"}`}>
        {comparison.harmful
          ? `Luật quay lui: nên gỡ thay đổi (${comparison.reasons.join("; ")}).`
          : "Luật quay lui: không có chỉ số nào tụt quá ngưỡng."}
      </p>
      <p className="text-xs text-muted-foreground">
        Một lần chạy mỗi vòng thì chênh 1–2 kịch bản đã ra vài điểm %. Sai giá, khuyến mãi còn có trần {decimal.format(comparison.hr_price_max)}% của đề.
      </p>
      <p className="text-xs wrap-anywhere text-muted-foreground">{comparison.before} → {comparison.after}</p>
    </div>
  )
}

export function RoundsTab({ data }: { data: C5RoundsResponse }) {
  const [showAllRuns, setShowAllRuns] = React.useState(false)
  const sortedRounds = [...data.rounds].sort((a, b) => b.id.localeCompare(a.id))
  const officialRuns = sortedRounds.filter((r) => OFFICIAL_RUN.test(r.id))
  const listedRuns = showAllRuns ? sortedRounds : officialRuns
  const byId = new Map(sortedRounds.map((round) => [round.id, round]))
  const comparison = data.comparison
  const round0 = comparison ? byId.get(comparison.before) : undefined
  const round1 = comparison ? byId.get(comparison.after) : undefined
  const aiReviewed = (data.status?.review.by_ai ?? 0) > 0
  const staffRun = data.status?.staff_run

  const official = sortedRounds.find((r) => /private-v2-final$/.test(r.id))
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <FinalResults staff={staffRun} official={official} />
      <details className="min-w-0">
        <summary className="cursor-pointer text-sm font-medium">Chi tiết: C.5 so với đề, từng câu trước / sau, chỉ số BTC cũ</summary>
        <div className="mt-3 flex min-w-0 flex-col gap-4">
      {data.status ? (
        <Card size="sm" className="min-w-0">
          <CardHeader>
            <CardTitle className="text-base">C.5 đang ở đâu</CardTitle>
            <CardDescription>So với yêu cầu M1 của đề: nguồn feedback, cơ chế, người duyệt, chứng minh bằng số.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="divide-y text-sm">
              {statusRows(data.status, comparison).map((row) => (
                <li key={row.title} className="flex items-start gap-2 py-2">
                  {LEVEL_ICON[row.level]}
                  <span className="min-w-0">
                    <span className="block font-medium">{row.title}</span>
                    <span className="block text-muted-foreground wrap-anywhere">{row.detail}</span>
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      <Card size="sm" className="min-w-0">
        <CardHeader>
          <CardTitle className="text-base">① Bổ sung có giúp trợ lý trả lời đúng hơn không?</CardTitle>
          <CardDescription>Cùng một bộ cuộc gọi, trước và sau khi nhân viên xử lý.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          {data.status?.gap_measurement ? (
            <p>Đã có số đo.</p>
          ) : staffRun ? (
            <StaffRun run={staffRun} />
          ) : (
            <>
              <p className="font-medium text-warning">Chưa đo.</p>
              <p className="text-muted-foreground">Khi có bộ ca (pilot KG15 – voucher thay quà), khối này sẽ hiện:</p>
              <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
                <li>Trả lời đúng câu đã bổ sung, kể cả khi khách hỏi cách khác</li>
                <li>Giữ đúng kiến thức cũ (không bị tài liệu mới đè)</li>
                <li>Từ chối đúng câu chưa bổ sung, không bịa</li>
                <li>Độ ổn định: ca đạt cả 3 lần, và danh sách ca lật đạt ↔ trượt</li>
              </ul>
            </>
          )}
        </CardContent>
      </Card>

      <Card size="sm" className="min-w-0">
        <CardHeader>
          <CardTitle className="text-base">② Có làm hỏng chỗ khác không?</CardTitle>
          <CardDescription>
            Chỉ số BTC trên cùng bộ kịch bản. Chỉ gọi là kém hơn khi vượt ngưỡng nhiễu của luật quay lui.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 px-2 text-sm sm:px-4">
          {comparison?.stale ? (
            <div className="space-y-1">
              <p className="font-medium text-warning">Chưa đo lại sau các thay đổi mới.</p>
              <p className="text-muted-foreground">{comparison.stale_reason} Lần đo cũ không phản ánh hệ thống hiện tại.</p>
            </div>
          ) : null}
          {comparison && round0 && round1 ? (
            comparison.stale ? (
              <details>
                <summary className="cursor-pointer text-muted-foreground">Lịch sử đo cũ: {comparison.before} → {comparison.after}</summary>
                <div className="mt-3"><OldComparison comparison={comparison} round0={round0} round1={round1} aiReviewed={aiReviewed} /></div>
              </details>
            ) : <OldComparison comparison={comparison} round0={round0} round1={round1} aiReviewed={aiReviewed} />
          ) : <p className="text-muted-foreground">Chưa có cặp vòng 0 và vòng 1 cùng một đợt để so sánh.</p>}
        </CardContent>
      </Card>

        </div>
      </details>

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

      <details className="pane min-w-0 p-3 text-sm">
        <summary className="cursor-pointer font-medium">
          Các đợt kiểm thử ({showAllRuns ? `tất cả ${sortedRounds.length}` : `${officialRuns.length} đợt chính thức`})
        </summary>
        <div className="mt-2 min-w-0 overflow-x-auto">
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
              </TableRow>
            </TableHeader>
            <TableBody>
              {listedRuns.map((r) => (
                <TableRow key={r.id}>
                  <TableCell className="max-w-0 truncate text-xs font-medium" title={r.id}>{r.id}</TableCell>
                  <TableCell className="text-right tabular-nums">{r.n_scenarios ?? "–"}</TableCell>
                  <TableCell className="text-right tabular-nums">{pct(r.system.tsr)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums md:table-cell">{pct(r.system.tsr_hard)}</TableCell>
                  <TableCell className="text-right tabular-nums">{pct(r.system.rqr)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums lg:table-cell">{pct(r.system.ccr)}</TableCell>
                  <TableCell className="text-right tabular-nums">{pct(r.system.hr_price_promo)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums xl:table-cell">{ms(r.system.ttft_p95_ms)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {data.rounds.length === 0 ? <p className="p-4 text-sm text-muted-foreground">Chưa có báo cáo kiểm thử nào.</p> : null}
          {sortedRounds.length > officialRuns.length ? (
            <Button variant="ghost" size="sm" className="mt-2" onClick={() => setShowAllRuns((v) => !v)}>
              {showAllRuns ? "Chỉ hiện đợt chính thức" : `Hiện tất cả (${sortedRounds.length}, gồm các lần chạy thử khi sửa lỗi)`}
            </Button>
          ) : null}
        </div>
      </details>
    </div>
  )
}
