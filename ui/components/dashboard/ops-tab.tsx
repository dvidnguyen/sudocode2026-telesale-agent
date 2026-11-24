"use client"

import Link from "next/link"
import * as React from "react"

import { AreaChart, BarList, Delta, Donut, Meter, type Slice } from "@/components/dashboard/charts"
import { Tile } from "@/components/dashboard/tile"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import {
  CHANNEL_COLOR,
  CHANNEL_ORDER,
  OUTCOME_COLOR,
  OUTCOME_ORDER,
  ROLE_COLOR,
  ROLE_LABEL,
  getOps,
  pct,
  tokens,
  usd,
  type OpsSummary,
} from "@/lib/dashboard"
import { CHANNEL_LABEL, OUTCOME_LABEL, ms, relativeTime } from "@/lib/format"

const OUTCOME_TEXT: Record<string, string> = { ...OUTCOME_LABEL, khong_ro: "Không rõ", chua_ket_thuc: "Chưa kết thúc" }
const CHANNEL_TEXT: Record<string, string> = { ...CHANNEL_LABEL, other: "Khác" }
const REASON_TEXT: Record<string, string> = {
  cau_hoi_y_te: "Câu hỏi y tế",
  ngoai_pham_vi_tai_lieu: "Ngoài phạm vi tài liệu",
  khach_yeu_cau_gap_nguoi: "Khách muốn gặp người",
  khieu_nai_nghiem_trong: "Khiếu nại nghiêm trọng",
  loi_he_thong: "Lỗi hệ thống",
  khach_mat_kien_nhan: "Khách mất kiên nhẫn",
  khac: "Khác",
}
const GUARD_TEXT: Record<string, string> = { regenerate: "Guard sinh lại", fallback: "Guard dùng câu cố định", flag: "Guard gắn cờ" }
const DAY_OPTIONS = [7, 30] as const
const TTFT_LIMIT = 3000 // đề A.6: TTFT p95 ≤ 3 s
const TOTAL_LIMIT = 8000 // total p95 ≤ 8 s

function shortDate(iso: string): string {
  const [, m, d] = iso.split("-")
  return `${d}/${m}`
}

// Vận hành: calls served by this gateway (ops_calls / ops_turns) and the offline review queues.
export function OpsTab() {
  const [days, setDays] = React.useState<(typeof DAY_OPTIONS)[number]>(7)
  const [data, setData] = React.useState<OpsSummary | null>(null)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    let cancelled = false
    getOps(days)
      .then((d) => {
        if (!cancelled) {
          setData(d)
          setError(null)
        }
      })
      .catch((e: { code?: string }) => {
        if (!cancelled) setError(e?.code === "ops_unavailable" ? "Gateway chưa mở bảng số liệu vận hành (cần Postgres)." : "Không kết nối được gateway.")
      })
    return () => {
      cancelled = true
    }
  }, [days])

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          Các cuộc chạy qua web UI{data ? `, ${shortDate(data.window.from)} – ${shortDate(data.window.to)}; % thay đổi so với ${days} ngày trước đó` : ""}.
        </p>
        <div role="group" aria-label="Khoảng thời gian" className="flex rounded-lg border p-0.5 text-sm">
          {DAY_OPTIONS.map((d) => (
            <button
              key={d}
              type="button"
              aria-pressed={days === d}
              onClick={() => setDays(d)}
              className="rounded-md px-2.5 py-1 text-muted-foreground transition-colors aria-pressed:bg-muted aria-pressed:font-medium aria-pressed:text-foreground"
            >
              {d} ngày
            </button>
          ))}
        </div>
      </div>
      {error ? <p className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{error}</p> : null}
      {!data ? (
        error ? null : (
          <div className="grid gap-3 md:grid-cols-4">
            {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}
          </div>
        )
      ) : (
        <OpsBody key={data.window.from} data={data} />
      )}
    </div>
  )
}

function OpsBody({ data }: { data: OpsSummary }) {
  const t = data.totals
  const prev = data.previous
  const [channel, setChannel] = React.useState<string | null>(null)
  const [kind, setKind] = React.useState<string | null>(null)

  const channelKeys = CHANNEL_ORDER.filter((c) => data.by_channel[c])
  const areaSeries = channelKeys.map((c) => ({
    key: c, label: CHANNEL_TEXT[c] ?? c, color: CHANNEL_COLOR[c], values: data.by_day.map((d) => d.channels[c] ?? 0),
  }))
  const channelSlices: Slice[] = channelKeys.map((c) => ({ key: c, label: CHANNEL_TEXT[c] ?? c, value: data.by_channel[c], color: CHANNEL_COLOR[c] }))
  const outcomeRows: Slice[] = OUTCOME_ORDER.filter((o) => data.outcomes[o]).map((o) => ({
    key: o, label: OUTCOME_TEXT[o] ?? o, value: data.outcomes[o], color: OUTCOME_COLOR[o] ?? "var(--viz-other)",
  }))
  const k = data.turn_kinds
  const kindSlices: Slice[] = [
    { key: "clean", label: "Trả lời bình thường", value: k.clean, color: "var(--viz-good)" },
    { key: "regenerated", label: "Guard bắt, sinh lại", value: k.regenerated, color: "var(--viz-warning)" },
    { key: "fallback", label: "Câu trả lời cố định", value: k.fallback, color: "var(--viz-critical)", hint: "Model lỗi, hoặc guard sinh lại vẫn sai" },
  ]
  const lat = data.latency
  const ttftScale = Math.max(TTFT_LIMIT * 1.25, lat.ttft_content.p95_ms ?? 0, lat.ttft.p95_ms ?? 0)
  const totalScale = Math.max(TOTAL_LIMIT * 1.25, lat.total.p95_ms ?? 0)
  const roleRows: Slice[] = Object.entries(data.cost.by_role).map(([role, u]) => ({
    key: role, label: ROLE_LABEL[role] ?? role, value: u.input + u.output, color: ROLE_COLOR[role] ?? "var(--viz-other)",
    hint: `${u.calls} lần gọi · vào ${tokens(u.input)} (cache ${tokens(u.cached)}) · ra ${tokens(u.output)}`,
  }))
  const tk = data.tickets
  const tickets = [
    { label: "Lượt model lỗi (câu cố định)", value: String(tk.fallback_turns), alert: tk.fallback_turns > 0 },
    ...(["regenerate", "fallback", "flag"] as const).map((a) => ({ label: GUARD_TEXT[a], value: String(tk.guard[a]), alert: a === "fallback" && tk.guard[a] > 0 })),
    { label: "Ticket QA đang mở / tổng", value: tk.c5.error ? "lỗi đọc" : `${tk.c5.by_status.open ?? 0} / ${tk.c5.total}`, alert: (tk.c5.by_status.open ?? 0) > 0 },
    { label: "Lỗ hổng kiến thức chờ duyệt / tổng", value: tk.knowledge_gaps.error ? "lỗi đọc" : `${tk.knowledge_gaps.pending} / ${tk.knowledge_gaps.total}`, alert: tk.knowledge_gaps.pending > 0 },
    ...integrationRows(data.integrations),
  ]

  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Tile label="Cuộc gọi" value={t.calls} badge={<Delta now={t.calls} before={prev.calls} />} hint={`${t.open} đang mở · ${t.identified} khách quen`} />
        <Tile
          label="Tỷ lệ chốt đơn"
          value={pct(t.close_rate)}
          badge={<Delta now={t.close_rate} before={prev.close_rate} points />}
          hint={t.ended ? `${t.closed} / ${t.ended} cuộc đã kết thúc` : "chưa có cuộc kết thúc"}
        />
        <Tile
          label="Cần người xử lý"
          value={t.handoffs}
          tone={t.handoffs ? "alert" : undefined}
          badge={<Delta now={t.handoffs} before={prev.handoffs} goodWhen="down" />}
          hint="agent đã chuyển máy"
        />
        <Tile
          label="Chi phí / cuộc"
          value={usd(data.cost.per_call_mean_usd)}
          badge={<Delta now={data.cost.per_call_mean_usd} before={prev.cost_per_call_usd} goodWhen="down" />}
          hint={data.cost.calls_priced ? `p95 ${usd(data.cost.per_call_p95_usd)} · ${data.cost.calls_priced} cuộc có giá` : "cần giá model ở trang Models"}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Lưu lượng cuộc gọi</CardTitle>
          <CardDescription>Theo ngày và kênh. Rê chuột hoặc dùng phím ← → trên biểu đồ để xem từng ngày.</CardDescription>
          <CardAction className="text-sm text-muted-foreground tabular-nums">{t.calls} cuộc</CardAction>
        </CardHeader>
        <CardContent>
          {t.calls ? (
            <AreaChart labels={data.by_day.map((d) => shortDate(d.date))} titles={data.by_day.map((d) => d.date.split("-").reverse().join("/"))} series={areaSeries} />
          ) : (
            <p className="text-sm text-muted-foreground">Chưa có cuộc nào. Mở một cuộc ở trang Hội thoại để bắt đầu.</p>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Kênh liên hệ</CardTitle>
            <CardAction className="text-sm text-muted-foreground">{t.calls} cuộc</CardAction>
          </CardHeader>
          <CardContent className="flex flex-col items-center gap-6 sm:flex-row">
            <Donut slices={channelSlices} total={t.calls} label="cuộc gọi" active={channel} onActive={setChannel} />
            <BarList rows={channelSlices} active={channel} onActive={setChannel} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Kết quả cuộc gọi</CardTitle>
            <CardDescription>Từ end_call, hoặc từ tool đã gọi khi chưa có.</CardDescription>
          </CardHeader>
          <CardContent>
            <BarList rows={outcomeRows} />
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Chất lượng trả lời</CardTitle>
            <CardDescription>Mỗi lượt agent trả lời ra sao sau guard.</CardDescription>
            <CardAction className="text-sm text-muted-foreground">{lat.turns} lượt</CardAction>
          </CardHeader>
          <CardContent className="flex flex-col items-center gap-6 sm:flex-row">
            <Donut slices={kindSlices} total={lat.turns} label="lượt" active={kind} onActive={setKind} />
            <div className="flex w-full min-w-0 flex-1 flex-col gap-4">
              <BarList rows={kindSlices} total={lat.turns} active={kind} onActive={setKind} />
              <div className="flex justify-between border-t pt-3 text-sm">
                <span className="text-muted-foreground">Cả lượt, trung vị</span>
                <span className="font-semibold tabular-nums">{ms(lat.total.p50_ms)}</span>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Thời gian phản hồi</CardTitle>
            <CardDescription>
              Vạch dọc là ngưỡng của đề (TTFT p95 ≤ 3 s, cả lượt p95 ≤ 8 s).{lat.turns < 100 ? ` Mới ${lat.turns} lượt, cần ≥ 100 để p95 có ý nghĩa.` : ""}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Meter label="Câu trả lời đầu · p50" value={lat.ttft_content.p50_ms} scale={ttftScale} threshold={TTFT_LIMIT} format={ms} />
            <Meter label="Câu trả lời đầu · p95" value={lat.ttft_content.p95_ms} scale={ttftScale} threshold={TTFT_LIMIT} format={ms} />
            <Meter label="Câu đầu (gồm câu chờ) · p95" value={lat.ttft.p95_ms} scale={ttftScale} threshold={TTFT_LIMIT} format={ms} />
            <Meter label="Cả lượt · p95" value={lat.total.p95_ms} scale={totalScale} threshold={TOTAL_LIMIT} format={ms} />
            <p className="text-xs text-muted-foreground">Chậm nhất {ms(lat.max_total_ms)}. Câu đầu gồm câu chờ của harness nên gần 0.</p>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Token theo vai trò</CardTitle>
            <CardDescription>Cuộc đã kết thúc, gồm bản nháp bị bỏ và lần sinh lại. Rê vào dòng để xem chi tiết.</CardDescription>
            <CardAction className="text-sm text-muted-foreground tabular-nums">{data.cost.total_usd !== null ? usd(data.cost.total_usd) : ""}</CardAction>
          </CardHeader>
          <CardContent>
            <BarList rows={roleRows} format={tokens} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Ticket lỗi</CardTitle>
            <CardDescription>Mỗi nguồn đếm riêng, không cộng gộp.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="flex flex-col divide-y text-sm">
              {tickets.map((r) => (
                <li key={r.label} className="flex items-center justify-between gap-3 rounded-sm px-1 py-2 transition-colors hover:bg-muted/50">
                  <span className="flex items-center gap-2 text-muted-foreground">
                    <span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: r.alert ? "var(--viz-critical)" : "var(--viz-grid)" }} />
                    {r.label}
                  </span>
                  <span className="font-semibold tabular-nums">{r.value}</span>
                </li>
              ))}
            </ul>
            {Object.keys(tk.guard_kinds).length ? (
              <p className="mt-3 text-xs text-muted-foreground">Guard bắt nhiều nhất: {Object.entries(tk.guard_kinds).map(([kk, n]) => `${kk} ${n}`).join(" · ")}</p>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Cần chú ý: cuộc chuyển cho người thật</CardTitle>
          <CardDescription>Bấm vào thời gian để mở cuộc ở trang Hội thoại.</CardDescription>
          <CardAction className="text-sm text-muted-foreground">{data.handoffs.length} cuộc</CardAction>
        </CardHeader>
        <CardContent>
          {data.handoffs.length ? (
            <Table className="table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead>Lúc</TableHead>
                  <TableHead>Kênh</TableHead>
                  <TableHead className="hidden md:table-cell">Khách</TableHead>
                  <TableHead className="w-[38%]">Lý do</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.handoffs.map((h) => (
                  <TableRow key={h.session_id}>
                    <TableCell title={new Date(h.started_at).toLocaleString("vi-VN")}>
                      <Link className="font-medium underline-offset-4 hover:underline" href={`/conversations?session=${encodeURIComponent(h.session_id)}`}>
                        {relativeTime(h.started_at)}
                      </Link>
                    </TableCell>
                    <TableCell>
                      <span className="flex items-center gap-1.5">
                        <span aria-hidden className="size-2 rounded-full" style={{ background: CHANNEL_COLOR[h.channel] ?? "var(--viz-other)" }} />
                        {CHANNEL_TEXT[h.channel] ?? h.channel}
                      </span>
                    </TableCell>
                    <TableCell className="hidden max-w-0 truncate md:table-cell">{h.customer_id ?? "Khách mới"}</TableCell>
                    <TableCell className="max-w-0 truncate">{h.reason ? (REASON_TEXT[h.reason] ?? h.reason) : "Không ghi lý do"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-sm text-muted-foreground">Không có cuộc nào cần chuyển máy.</p>
          )}
        </CardContent>
      </Card>
    </>
  )
}


/** Google Calendar (callbacks on the team calendar) and Google Sheets (price list vs catalog) rows. */
function integrationRows(g: OpsSummary["integrations"]): { label: string; value: string; alert: boolean }[] {
  if (!g) return []
  const cal = g.google_calendar
  const sheet = g.google_sheets
  const server = (s: string, configured: boolean) => (!configured ? "chưa cấu hình" : s === "ready" ? null : s === "starting" ? "đang kết nối" : s)
  const calState = server(cal.server, cal.configured)
  const ev = cal.events
  const rows = [{
    label: "Google Calendar: lịch gọi lại đã lên lịch team",
    value: calState ?? (!cal.sync ? "đồng bộ đang tắt" : ev ? `${ev.synced + ev.moved}${ev.retrying + ev.failed ? ` · lỗi ${ev.retrying + ev.failed}` : ""}` : "0"),
    alert: Boolean(calState && cal.configured) || Boolean(ev && ev.failed > 0),
  }]
  const sheetState = server(sheet.server, sheet.configured)
  const c = sheet.counts
  rows.push({
    label: "Google Sheets: bảng giá lệch catalog",
    value: sheetState ?? (sheet.error ? (sheet.error === "no_tab" ? "chưa có tab bang_gia" : `lỗi ${sheet.error}`) : c ? `${c.mismatch + c.missing + c.extra + c.unreadable} / ${c.match + c.mismatch + c.missing + c.unreadable}` : "chưa kiểm"),
    alert: Boolean(c && c.mismatch + c.missing + c.extra + c.unreadable > 0) || Boolean(sheet.error),
  })
  return rows
}
