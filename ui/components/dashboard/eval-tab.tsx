"use client"

import { CircleCheck, CircleMinus, CircleX } from "lucide-react"
import * as React from "react"

import { PairedBars, type Pair } from "@/components/dashboard/charts"
import { Tile } from "@/components/dashboard/tile"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { ROLE_LABEL, getEvalRun, listEvalRuns, pct, tokens, usd, type EvalRun, type EvalRunRef, type MetricRow, type RunCost } from "@/lib/dashboard"
import { ms } from "@/lib/format"

function runLabel(r: EvalRunRef): string {
  return `${r.name} · ${r.n_scenarios ?? "?"} kịch bản${r.has_baseline ? "" : " · không baseline"}`
}

function value(row: MetricRow, v: number | null): string {
  if (v === null || v === undefined) return "–"
  if (row.key.startsWith("latency")) return ms(v)
  if (row.label.includes("%")) return pct(v)
  return v.toLocaleString("vi-VN", { maximumFractionDigits: 2 })
}

function Verdict({ pass }: { pass: boolean | null }) {
  if (pass === null) return <span className="text-muted-foreground">–</span>
  return pass ? (
    <span className="inline-flex items-center gap-1"><CircleCheck aria-hidden className="size-4 text-success" />Đạt</span>
  ) : (
    <span className="inline-flex items-center gap-1"><CircleX aria-hidden className="size-4 text-destructive" />Chưa đạt</span>
  )
}

// Chất lượng (C.4): one eval run's metrics against the no-memory baseline, read from its report.json.
export function EvalTab() {
  const [runs, setRuns] = React.useState<EvalRunRef[] | null>(null)
  const [name, setName] = React.useState<string | null>(null)
  const [run, setRun] = React.useState<EvalRun | null>(null)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    listEvalRuns()
      .then((r) => {
        setRuns(r.runs)
        setName(r.default)
      })
      .catch(() => setError("Không kết nối được gateway."))
  }, [])

  React.useEffect(() => {
    if (!name) return
    let cancelled = false
    getEvalRun(name)
      .then((r) => {
        if (!cancelled) setRun(r)
      })
      .catch(() => {
        if (!cancelled) setError(`Không đọc được run ${name}.`)
      })
    return () => {
      cancelled = true
    }
  }, [name])

  const current = runs?.find((r) => r.name === name)
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="min-w-0 text-sm text-muted-foreground">
          Số từ <code className="text-xs">eval/runs/*/report.json</code> (script <code className="text-xs">reference_eval.py</code> của BTC). Chỉ đọc, không chạy eval.
        </p>
        {runs?.length ? (
          <Select items={Object.fromEntries(runs.map((r) => [r.name, runLabel(r)]))} value={name} onValueChange={(v) => v && (setRun(null), setName(v))}>
            <SelectTrigger aria-label="Chọn run" className="max-w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {runs.map((r) => (
                  <SelectItem key={r.name} value={r.name}>{runLabel(r)}</SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        ) : null}
      </div>
      {error ? <p className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{error}</p> : null}
      {runs && !runs.length ? <p className="text-sm text-muted-foreground">Chưa có run nào có report.json.</p> : null}
      {current && (current.n_scenarios ?? 0) < 20 ? (
        <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">
          Run này chỉ có {current.n_scenarios} kịch bản (pilot). Đừng so với run đủ bộ.
        </p>
      ) : null}
      {!run ? (
        error || (runs && !runs.length) ? null : (
          <div className="grid gap-3 md:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-20" />
            ))}
          </div>
        )
      ) : (
        <RunBody run={run} />
      )}
    </div>
  )
}

// Key C.4 rows as paired bars; `better` says which direction is an improvement.
function pairs(run: EvalRun): Pair[] {
  const spec: [string, string, "up" | "down", (v: number | null) => string][] = [
    ["repeat_question_rate.value", "Repeat-Question Rate", "down", pct],
    ["context_carryover_rate.value", "Context Carryover Rate", "up", pct],
    ["task_success_rate.value", "Task Success Rate", "up", pct],
    ["hallucination_rate.price_promo_only.value", "Hallucination giá & KM", "down", pct],
    ["hallucination_rate.value", "Hallucination mọi claim", "down", pct],
    ["latency.ttft.p95_ms", "TTFT p95", "down", ms],
    ["latency.total.p95_ms", "Cả lượt p95", "down", ms],
  ]
  return spec.flatMap(([key, label, better, format]) => {
    const r = run.rows.find((x) => x.key === key)
    return r ? [{ key, label, baseline: r.baseline, system: r.system, better, format, note: r.threshold ? `Ngưỡng: ${r.threshold}` : undefined }] : []
  })
}

function closedShare(c: { n_closed: number | null; n_scenarios: number | null } | null): string {
  if (!c || c.n_closed === null || !c.n_scenarios) return "–"
  return `${c.n_closed}/${c.n_scenarios} journey chốt (${pct((100 * c.n_closed) / c.n_scenarios)})`
}

function RunBody({ run }: { run: EvalRun }) {
  const row = (key: string) => run.rows.find((r) => r.key === key)
  const rqr = run.comparison?.rqr_relative_reduction_pct
  const tsr = row("task_success_rate.value")
  const hr = row("hallucination_rate.price_promo_only.value")
  const ctc = run.calls_to_close
  return (
    <>
      {run.note ? <p className="text-sm text-muted-foreground">{run.note}</p> : null}
      <div className="stagger grid gap-4 md:grid-cols-4">
        <Tile
          label="Repeat-Question Rate giảm"
          value={typeof rqr === "number" ? pct(rqr) : "–"}
          hint={<span className="flex items-center gap-2"><Verdict pass={row("repeat_question_rate.value")?.pass ?? null} /> ngưỡng ≥ 40% so với baseline</span>}
        />
        <Tile label="Task Success Rate" value={pct(tsr?.system)} hint={<span className="flex items-center gap-2"><Verdict pass={tsr?.pass ?? null} /> baseline {pct(tsr?.baseline)} · ngưỡng ≥ 70%</span>} />
        <Tile label="Hallucination giá & KM" value={pct(hr?.system)} hint={<span className="flex items-center gap-2"><Verdict pass={hr?.pass ?? null} /> baseline {pct(hr?.baseline)} · ngưỡng ≤ 5%</span>} />
        <Tile label="Calls-to-Close" value={ctc.system.value ?? "–"} hint={`${closedShare(ctc.system)} · baseline ${ctc.baseline?.value ?? "–"}, ${closedShare(ctc.baseline)}`} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Hệ thống so với baseline</CardTitle>
          <CardDescription>Mỗi chỉ số hai thanh trên cùng thang. Rê vào dòng để xem ngưỡng của đề.</CardDescription>
        </CardHeader>
        <CardContent>
          <PairedBars rows={pairs(run)} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Bảng chỉ số C.4: hệ thống so với baseline</CardTitle>
          <CardDescription>
            Baseline = cùng model, cùng bộ test, không có bộ nhớ.{run.latency_warning ? ` Độ trễ: ${run.latency_warning}.` : ""}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Table className="table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead className="w-[38%]">Chỉ số</TableHead>
                <TableHead className="text-right">Baseline</TableHead>
                <TableHead className="text-right">Hệ thống</TableHead>
                <TableHead className="hidden md:table-cell">Ngưỡng</TableHead>
                <TableHead>Đạt</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {run.rows.map((r) => (
                <TableRow key={r.key}>
                  <TableCell className="max-w-0 truncate" title={r.label}>{r.label}</TableCell>
                  <TableCell className="text-right tabular-nums text-muted-foreground">{value(r, r.baseline)}</TableCell>
                  <TableCell className="text-right font-medium tabular-nums">{value(r, r.system)}</TableCell>
                  <TableCell className="hidden max-w-0 truncate text-muted-foreground md:table-cell" title={r.threshold ?? undefined}>{r.threshold ?? "–"}</TableCell>
                  <TableCell><Verdict pass={r.pass} /></TableCell>
                </TableRow>
              ))}
              <TableRow>
                <TableCell>Tool-Call Accuracy</TableCell>
                <TableCell className="text-right text-muted-foreground">–</TableCell>
                <TableCell className="text-right text-muted-foreground">chưa có</TableCell>
                <TableCell className="hidden md:table-cell text-muted-foreground">–</TableCell>
                <TableCell><span className="inline-flex items-center gap-1 text-muted-foreground"><CircleMinus aria-hidden className="size-4" />chưa có script</span></TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Chi phí mỗi cuộc</CardTitle>
            <CardDescription>Từ token trong trace, giá theo danh mục Models của model ghi trong trace; token cache tính giá vào.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-2">
            <CostBlock title="Hệ thống" cost={run.cost.system} />
            <CostBlock title="Baseline" cost={run.cost.baseline} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>RAG chính sách: Recall@k</CardTitle>
            <CardDescription>{run.rag ? `Biến thể ${run.rag.variant}, ${run.rag.n_questions ?? "?"} câu hỏi (đo riêng, không theo run).` : "Chưa có báo cáo RAG."}</CardDescription>
          </CardHeader>
          {run.rag ? (
            <CardContent>
              <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-2 text-sm">
                <dt className="text-muted-foreground">Recall@3</dt>
                <dd className="text-right tabular-nums">{pct(run.rag["recall@3"])} <span className="text-muted-foreground">({run.rag["recall@3_hits"]})</span></dd>
                <dt className="text-muted-foreground">Recall@5</dt>
                <dd className="text-right tabular-nums">{pct(run.rag["recall@5"])} <span className="text-muted-foreground">({run.rag["recall@5_hits"]})</span></dd>
                <dt className="text-muted-foreground">Multi-hop đủ ý @5</dt>
                <dd className="text-right tabular-nums">{pct(run.rag["multi_hop_full_recall@5"])} <span className="text-muted-foreground">({run.rag["multi_hop_full_recall@5_hits"]})</span></dd>
              </dl>
            </CardContent>
          ) : null}
        </Card>
      </div>
    </>
  )
}

function CostBlock({ title, cost }: { title: string; cost: RunCost | null }) {
  if (!cost) {
    return (
      <div>
        <p className="text-sm font-medium">{title}</p>
        <p className="text-sm text-muted-foreground">Run không có trace này.</p>
      </div>
    )
  }
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <p className="text-sm font-medium">{title}</p>
      <p className="text-2xl font-semibold tabular-nums">{cost.priced ? usd(cost.per_call_mean_usd) : "–"}</p>
      <p className="text-xs text-muted-foreground">
        {cost.priced ? `p95 ${usd(cost.per_call_p95_usd)} · ${cost.calls} cuộc · ${cost.model}` : `Danh mục Models chưa có giá cho ${cost.model ?? "model của trace"}.`}
      </p>
      {!cost.all_roles ? <p className="text-xs text-muted-foreground">Trace cũ: chỉ có token agent, đây là cận dưới.</p> : null}
      <ul className="mt-1 text-xs text-muted-foreground">
        {Object.entries(cost.by_role).map(([role, u]) => (
          <li key={role} className="flex justify-between gap-2">
            <span className="truncate">{ROLE_LABEL[role] ?? role}</span>
            <span className="tabular-nums">{tokens(u.input)} vào · {tokens(u.output)} ra</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
