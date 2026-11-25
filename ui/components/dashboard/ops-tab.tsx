"use client"

import { CalendarDays, ChartColumn, Headset, PhoneCall, ShieldCheck, Sparkles, Target, UserRoundCheck } from "lucide-react"
import Link from "next/link"
import * as React from "react"

import { BarList, CountUp, DayBars, Delta, Donut, HeatCalendar, Meter, Ring, SegmentedBar, type Slice } from "@/components/dashboard/charts"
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
  const [days, setDays] = React.useState<(typeof DAY_OPTIONS)[number]>(30)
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
        <div role="group" aria-label="Khoảng thời gian" className="pane flex rounded-xl! p-1 text-sm">
          {DAY_OPTIONS.map((d) => (
            <button
              key={d}
              type="button"
              aria-pressed={days === d}
              onClick={() => setDays(d)}
              className="rounded-lg px-3 py-1 text-muted-foreground transition-colors aria-pressed:bg-primary/10 aria-pressed:font-medium aria-pressed:text-(--link)"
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
  const [outcome, setOutcome] = React.useState<string | null>(null)

  const channelKeys = CHANNEL_ORDER.filter((c) => data.by_channel[c])
  const daySeries = channelKeys.map((c) => ({
    key: c, label: CHANNEL_TEXT[c] ?? c, color: CHANNEL_COLOR[c], values: data.by_day.map((d) => d.channels[c] ?? 0),
  }))
  const channelSlices: Slice[] = channelKeys.map((c) => ({ key: c, label: CHANNEL_TEXT[c] ?? c, value: data.by_channel[c], color: CHANNEL_COLOR[c] }))
  const outcomeRows: Slice[] = OUTCOME_ORDER.filter((o) => data.outcomes[o]).map((o) => ({
    key: o, label: OUTCOME_TEXT[o] ?? o, value: data.outcomes[o], color: OUTCOME_COLOR[o],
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
    <div className="flex flex-col gap-4">
      <div className="stagger grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="sm:col-span-2 xl:col-span-3">
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><PhoneCall aria-hidden className="size-4 text-(--viz-1)" />Kết quả cuộc gọi</CardTitle>
            <CardAction className="text-sm text-muted-foreground">{t.open} đang mở · {t.identified} khách quen</CardAction>
          </CardHeader>
          <CardContent className="flex flex-col gap-6 lg:flex-row lg:items-center lg:gap-12">
            <div className="flex shrink-0 flex-col gap-2">
              <span className="text-5xl font-semibold tracking-tight"><CountUp value={t.calls} /> <span className="text-base font-normal tracking-normal text-muted-foreground">cuộc</span></span>
              <span className="flex items-center gap-2 text-xs text-muted-foreground"><Delta now={t.calls} before={prev.calls} /> so với kỳ trước</span>
            </div>
            <div className="min-w-0 flex-1"><SegmentedBar slices={outcomeRows} active={outcome} onActive={setOutcome} /></div>
          </CardContent>
        </Card>
        <Card className="sm:col-span-2 xl:col-span-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Headset aria-hidden className="size-4 text-(--viz-4)" />Cần người xử lý</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            <span className={`text-5xl font-semibold tracking-tight ${t.handoffs ? "text-destructive" : ""}`}><CountUp value={t.handoffs} /></span>
            <span className="flex items-center gap-2 text-xs text-muted-foreground"><Delta now={t.handoffs} before={prev.handoffs} goodWhen="down" /> agent đã chuyển máy</span>
          </CardContent>
        </Card>
        <RingCard icon={<Target aria-hidden className="size-4 text-(--viz-1)" />} title="Chốt đơn" value={t.close_rate} color="var(--viz-1)" figure={t.closed} of={t.ended} hint="cuộc đã kết thúc" badge={<Delta now={t.close_rate} before={prev.close_rate} points />} />
        <RingCard icon={<UserRoundCheck aria-hidden className="size-4 text-(--viz-2)" />} title="Khách quen" value={t.calls ? (100 * t.identified) / t.calls : null} color="var(--viz-2)" figure={t.identified} of={t.calls} hint="cuộc nhận diện được khách" />
        <RingCard icon={<ShieldCheck aria-hidden className="size-4 text-(--viz-3)" />} title="Trả lời trọn vẹn" value={lat.turns ? (100 * k.clean) / lat.turns : null} color="var(--viz-3)" figure={k.clean} of={lat.turns} hint="lượt không cần guard sửa" />
        <Card className="sm:col-span-2 xl:col-span-1 xl:row-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><CalendarDays aria-hidden className="size-4 text-(--viz-1)" />Nhịp cuộc gọi</CardTitle>
            <CardAction className="text-sm text-muted-foreground">{shortDate(data.window.from)} – {shortDate(data.window.to)}</CardAction>
          </CardHeader>
          <CardContent className="flex flex-col gap-6">
            <HeatCalendar days={data.by_day.map((d) => ({ date: d.date, value: d.total }))} />
            <div className="flex flex-col gap-2">
              <span className="text-sm text-muted-foreground">Chi phí / cuộc</span>
              <span className="text-3xl font-semibold tracking-tight">{data.cost.per_call_mean_usd === null ? "–" : <CountUp value={data.cost.per_call_mean_usd} format={(v) => usd(v)} />}</span>
              <span className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <Delta now={data.cost.per_call_mean_usd} before={prev.cost_per_call_usd} goodWhen="down" />
                {data.cost.calls_priced ? `p95 ${usd(data.cost.per_call_p95_usd)} · ${data.cost.calls_priced} cuộc có giá` : "cần giá model ở trang Models"}
              </span>
            </div>
          </CardContent>
        </Card>
        <Card className="sm:col-span-2 xl:col-span-3">
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><ChartColumn aria-hidden className="size-4 text-(--viz-1)" />Lưu lượng theo ngày</CardTitle>
            <CardDescription>Rê chuột hoặc dùng phím ← → để xem từng ngày.</CardDescription>
          </CardHeader>
          <CardContent>
            {t.calls ? (
              <DayBars labels={data.by_day.map((d) => shortDate(d.date))} titles={data.by_day.map((d) => d.date.split("-").reverse().join("/"))} series={daySeries} />
            ) : (
              <p className="text-sm text-muted-foreground">Chưa có cuộc nào. Mở một cuộc ở trang Hội thoại để bắt đầu.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="stagger grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Kênh liên hệ</CardTitle>
            <CardAction className="text-sm text-muted-foreground">{t.calls} cuộc</CardAction>
          </CardHeader>
          <CardContent className="flex flex-col items-center gap-6">
            <Donut slices={channelSlices} total={t.calls} label="cuộc gọi" active={channel} onActive={setChannel} />
            <div className="flex w-full"><BarList rows={channelSlices} active={channel} onActive={setChannel} /></div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Thời gian phản hồi</CardTitle>
            <CardDescription>
              Vạch dọc là ngưỡng của đề (TTFT p95 ≤ 3 s, cả lượt p95 ≤ 8 s).{lat.turns < 100 ? ` Mới ${lat.turns} lượt, cần ≥ 100 để p95 có ý nghĩa.` : ""}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <Meter label="Câu trả lời đầu · p50" value={lat.ttft_content.p50_ms} scale={ttftScale} threshold={TTFT_LIMIT} format={ms} />
            <Meter label="Câu trả lời đầu · p95" value={lat.ttft_content.p95_ms} scale={ttftScale} threshold={TTFT_LIMIT} format={ms} />
            <Meter label="Câu đầu (gồm câu chờ) · p95" value={lat.ttft.p95_ms} scale={ttftScale} threshold={TTFT_LIMIT} format={ms} />
            <Meter label="Cả lượt · p50" value={lat.total.p50_ms} scale={totalScale} threshold={TOTAL_LIMIT} format={ms} />
            <Meter label="Cả lượt · p95" value={lat.total.p95_ms} scale={totalScale} threshold={TOTAL_LIMIT} format={ms} />
            <p className="text-xs text-muted-foreground">Chậm nhất {ms(lat.max_total_ms)}. Câu đầu gồm câu chờ của harness nên gần 0.</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Chất lượng trả lời</CardTitle>
            <CardDescription>Mỗi lượt agent trả lời ra sao sau guard.</CardDescription>
            <CardAction className="text-sm text-muted-foreground">{lat.turns} lượt</CardAction>
          </CardHeader>
          <CardContent><BarList rows={kindSlices} total={lat.turns} /></CardContent>
        </Card>
      </div>

      <div className="stagger grid gap-4 lg:grid-cols-2">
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
            <ul className="flex flex-col text-sm">
              {tickets.map((r) => (
                <li key={r.label} className="flex items-center justify-between gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-foreground/4">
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

      {data.copilot ? <CopilotUsage copilot={data.copilot} /> : null}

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
    </div>
  )
}

// One share with its ring, Provit style: figure / whole on the left, ring on the right.
function RingCard({ icon, title, value, color, figure, of, hint, badge }: {
  icon: React.ReactNode
  title: string
  value: number | null
  color: string
  figure: number
  of: number
  hint: string
  badge?: React.ReactNode
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">{icon}{title}</CardTitle>
      </CardHeader>
      <CardContent className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1.5">
          <span className="text-3xl font-semibold tracking-tight"><CountUp value={figure} /><span className="text-sm font-normal tracking-normal text-muted-foreground"> / {of}</span></span>
          {badge}
          <span className="text-xs text-muted-foreground">{hint}</span>
        </div>
        <Ring value={value} color={color} label={title} />
      </CardContent>
    </Card>
  )
}

// How the staff used the agent's suggestions in copilot calls (turns sent in the window).
function CopilotUsage({ copilot }: { copilot: NonNullable<OpsSummary["copilot"]> }) {
  const t = copilot.total
  const slices: Slice[] = [
    { key: "as_is", label: "Gửi nguyên gợi ý", value: t.as_is, color: "var(--viz-1)" },
    { key: "edited", label: "Sửa gợi ý rồi gửi", value: t.edited, color: "var(--viz-2)" },
    { key: "own_words", label: "Tự viết", value: t.own_words, color: "var(--viz-3)" },
  ]
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Sparkles aria-hidden className="size-4 text-(--viz-1)" />Copilot theo nhân viên</CardTitle>
        <CardDescription>Nhân viên dùng gợi ý của agent ra sao, tính trên các lượt đã gửi.</CardDescription>
        <CardAction className="text-sm text-muted-foreground">{t.turns} lượt</CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {t.turns ? (
          <>
            <BarList rows={slices} total={t.turns} />
            <Table className="table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead>Nhân viên</TableHead>
                  <TableHead className="w-16 text-right">Lượt</TableHead>
                  <TableHead className="w-28 text-right">Nguyên gợi ý</TableHead>
                  <TableHead className="hidden text-right md:table-cell">Sửa giúp · đổi giọng</TableHead>
                  <TableHead className="hidden text-right md:table-cell">Duyệt (có sửa) · từ chối</TableHead>
                  <TableHead className="w-32 text-right">Còn cảnh báo</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {copilot.staff.map((s) => (
                  <TableRow key={s.author ?? ""}>
                    <TableCell className="max-w-0 truncate font-medium">{s.author ?? <span className="text-muted-foreground">Chưa đăng nhập</span>}</TableCell>
                    <TableCell className="text-right tabular-nums">{s.turns}</TableCell>
                    <TableCell className="text-right tabular-nums">{Math.round((100 * s.as_is) / s.turns)}%</TableCell>
                    <TableCell className="hidden text-right tabular-nums md:table-cell">{s.fixes} · {s.tones}</TableCell>
                    <TableCell className="hidden text-right tabular-nums md:table-cell">{s.approved} ({s.approved_edited}) · {s.refused}</TableCell>
                    <TableCell className={`text-right tabular-nums ${s.sent_with_alerts ? "text-destructive" : ""}`}>{s.sent_with_alerts}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">Chưa có lượt copilot nào trong khoảng này.</p>
        )}
      </CardContent>
    </Card>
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
