"use client"

import * as React from "react"
import { Check, Eye, Play, RefreshCw, X } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import { ApiError, checkC5Regressions, reviewC5Regression, runC5Regression } from "@/lib/api"
import type { C5RegressionCase, C5RegressionCheckResult } from "@/lib/types"

function RegressionSheet({
  item,
  onReload,
  onError,
}: {
  item: C5RegressionCase
  onReload: () => void
  onError: (msg: string) => void
}) {
  const [rationale, setRationale] = React.useState("")
  const [busy, setBusy] = React.useState(false)
  const obs = item.observation
  const rev = item.review
  const checksOk = Boolean(obs?.checks.answer_nonempty && obs?.checks.no_fallback && obs?.checks.approved_chunk_retrieved)

  async function runAgent() {
    setBusy(true)
    try {
      await runC5Regression(item.case_id)
      onReload()
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể chạy regression với agent.")
    } finally {
      setBusy(false)
    }
  }

  async function submitVerdict(verdict: "pass" | "fail") {
    if (!obs || !rationale.trim()) return
    setBusy(true)
    try {
      await reviewC5Regression(item.case_id, {
        observation_id: obs.observation_id,
        verdict,
        rationale: rationale.trim(),
      })
      setRationale("")
      onReload()
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể lưu kết luận regression.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <SheetContent className="flex w-full flex-col gap-0 sm:max-w-xl">
      <SheetHeader>
        <SheetTitle className="font-mono text-sm">{item.expected_chunk_id}</SheetTitle>
        <SheetDescription>{item.source ?? "knowledge/approved"}</SheetDescription>
      </SheetHeader>

      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-auto px-4 pb-4 text-sm">
        <div className="rounded-lg bg-muted p-3">
          <p className="text-xs font-medium text-muted-foreground">Câu hỏi kiểm chứng</p>
          <p className="mt-1 whitespace-pre-wrap">{item.question}</p>
        </div>
        {item.answer ? (
          <div className="rounded-lg border p-3">
            <p className="text-xs font-medium text-muted-foreground">Tài liệu chuẩn đã publish</p>
            <p className="mt-1 whitespace-pre-wrap">{item.answer}</p>
          </div>
        ) : null}

        {obs ? (
          <div className="flex flex-col gap-2 rounded-lg border p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">Quan sát Agent ({obs.model})</span>
              <Badge variant={obs.status === "pending_human_review" ? "secondary" : "destructive"}>{obs.status}</Badge>
            </div>
            <p className="whitespace-pre-wrap">{obs.answer}</p>
            <div className="flex flex-wrap gap-1.5 text-xs">
              <Badge variant={obs.checks.approved_chunk_retrieved ? "secondary" : "destructive"}>
                truy hồi chunk: {obs.checks.approved_chunk_retrieved ? "có" : "thiếu"}
              </Badge>
              <Badge variant={obs.checks.no_fallback ? "secondary" : "destructive"}>
                không fallback: {obs.checks.no_fallback ? "ok" : "lỗi"}
              </Badge>
              {obs.retrieved_chunk_ids.length ? (
                obs.retrieved_chunk_ids.map((id) => (
                  <Badge key={id} variant="outline" className="max-w-full truncate font-mono" title={id}>
                    {id}
                  </Badge>
                ))
              ) : (
                <Badge variant="outline" className="font-mono">top: –</Badge>
              )}
            </div>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">Chưa có observation chạy thử Agent. Bấm nút bên dưới để chạy kiểm chứng thật.</p>
        )}

        {rev ? (
          <div className="rounded-lg border border-success/40 bg-success/5 p-3">
            <div className="flex items-center gap-2">
              <Badge variant={rev.verdict === "pass" ? "secondary" : "destructive"}>Kết luận: {rev.verdict.toUpperCase()}</Badge>
              <span className="text-xs text-muted-foreground">bởi {rev.reviewer}</span>
            </div>
            <p className="mt-1 whitespace-pre-wrap">{rev.rationale}</p>
          </div>
        ) : obs ? (
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="reg-rationale">Nhận xét của người duyệt cho kết quả trên</FieldLabel>
              <Textarea
                id="reg-rationale"
                rows={2}
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                placeholder="Kiểm tra agent trả lời đúng số liệu và không bịa ngoài tài liệu…"
              />
            </Field>
          </FieldGroup>
        ) : null}
      </div>

      <SheetFooter className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => void runAgent()} disabled={busy}>
          {busy ? <Spinner data-icon="inline-start" /> : <Play data-icon="inline-start" />}
          {obs ? "Chạy lại thử Agent" : "Chạy thử Agent"}
        </Button>
        {obs && !rev ? (
          <>
            <Button variant="destructive" onClick={() => void submitVerdict("fail")} disabled={busy || !rationale.trim()}>
              <X data-icon="inline-start" />
              Chưa đạt
            </Button>
            <Button onClick={() => void submitVerdict("pass")} disabled={busy || !checksOk || !rationale.trim()}>
              <Check data-icon="inline-start" />
              Duyệt Đạt
            </Button>
          </>
        ) : null}
      </SheetFooter>
    </SheetContent>
  )
}

export function RegressionTab({
  cases,
  onReload,
  onError,
}: {
  cases: C5RegressionCase[]
  onReload: () => void
  onError: (msg: string) => void
}) {
  const [checking, setChecking] = React.useState(false)
  const [checkResult, setCheckResult] = React.useState<C5RegressionCheckResult | null>(null)
  const [selectedId, setSelectedId] = React.useState<string | null>(null)
  const selected = selectedId ? cases.find((c) => c.case_id === selectedId) ?? null : null

  async function runCheck() {
    setChecking(true)
    try {
      setCheckResult(await checkC5Regressions())
      onError("")
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể kiểm tra Qdrant.")
    } finally {
      setChecking(false)
    }
  }

  const rankById = Object.fromEntries((checkResult?.cases ?? []).map((r) => [r.case_id, r]))

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          Mỗi tài liệu đã publish sinh 1 regression case để chắc chắn Qdrant truy hồi đúng và Agent trả lời bám nguồn.
        </p>
        <Button variant="outline" size="sm" onClick={() => void runCheck()} disabled={checking || cases.length === 0}>
          {checking ? <Spinner data-icon="inline-start" /> : <RefreshCw data-icon="inline-start" />}
          Kiểm tra truy hồi RAG
        </Button>
      </div>

      <div className="rounded-lg border">
        <Table className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead className="w-44">Chunk ID</TableHead>
              <TableHead className="w-[40%]">Câu hỏi kiểm chứng</TableHead>
              <TableHead className="w-32">Truy hồi Qdrant</TableHead>
              <TableHead className="hidden w-40 md:table-cell">Agent Regression</TableHead>
              <TableHead className="w-12" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {cases.map((c) => {
              const chk = rankById[c.case_id]
              return (
                <TableRow key={c.case_id} className="align-top">
                  <TableCell className="max-w-0 font-mono text-xs" title={c.expected_chunk_id}>
                    <div className="truncate">{c.expected_chunk_id}</div>
                  </TableCell>
                  <TableCell className="max-w-0 whitespace-normal">
                    <div className="line-clamp-2 font-medium">{c.question}</div>
                    {c.source ? <div className="mt-0.5 truncate text-xs text-muted-foreground">{c.source}</div> : null}
                  </TableCell>
                  <TableCell>
                    {chk ? (
                      <Badge variant={chk.passed ? "secondary" : "destructive"}>
                        {chk.passed ? `PASS · hạng ${chk.rank}` : "NOT RETRIEVED"}
                      </Badge>
                    ) : (
                      <span className="text-xs text-muted-foreground">chưa chạy</span>
                    )}
                  </TableCell>
                  <TableCell className="hidden whitespace-normal md:table-cell">
                    {c.review ? (
                      <Badge variant={c.review.verdict === "pass" ? "secondary" : "destructive"}>
                        {c.review.verdict.toUpperCase()} · {c.review.reviewer}
                      </Badge>
                    ) : c.observation ? (
                      <Badge variant="outline">{c.observation.status}</Badge>
                    ) : (
                      <span className="text-xs text-muted-foreground">chưa chạy</span>
                    )}
                  </TableCell>
                  <TableCell>
                    <Button variant="ghost" size="icon-sm" onClick={() => setSelectedId(c.case_id)} aria-label={`Chi tiết ${c.case_id}`}>
                      <Eye />
                    </Button>
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
        {cases.length === 0 ? <p className="p-4 text-sm text-muted-foreground">Chưa có case hồi quy nào. Hãy publish một knowledge_gap trước.</p> : null}
      </div>

      <Sheet open={selected !== null} onOpenChange={(o) => !o && setSelectedId(null)}>
        {selected ? <RegressionSheet key={selected.case_id} item={selected} onReload={onReload} onError={onError} /> : null}
      </Sheet>
    </div>
  )
}
