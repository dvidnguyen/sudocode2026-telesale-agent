"use client"

import * as React from "react"
import { Check, ChevronDown, Code2, Eye, Play, RefreshCw, X } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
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
  const [showDetails, setShowDetails] = React.useState(false)
  const obs = item.observation
  const rev = item.review
  const checksOk = Boolean(obs?.checks.answer_nonempty && obs?.checks.no_fallback && obs?.checks.approved_chunk_retrieved)

  async function runAgent() {
    setBusy(true)
    try {
      await runC5Regression(item.case_id)
      onReload()
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể chạy kiểm tra câu trả lời của trợ lý.")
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
      onError(e instanceof ApiError ? e.message : "Không thể lưu kết luận kiểm chứng.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <SheetContent className="flex w-full flex-col gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-2xl">
      <SheetHeader className="border-b">
        <SheetTitle className="text-base">Kiểm chứng câu trả lời sau bổ sung</SheetTitle>
        <SheetDescription>Đảm bảo trợ lý tìm đúng tài liệu mới và trả lời đầy đủ, trung thực</SheetDescription>
      </SheetHeader>

      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-auto p-4 text-sm">
        <div className="rounded-lg bg-muted p-3">
          <p className="text-xs font-medium text-muted-foreground">Câu hỏi kiểm chứng</p>
          <p className="mt-1 whitespace-pre-wrap font-medium">{item.question}</p>
        </div>

        {item.answer ? (
          <div className="rounded-lg border p-3">
            <p className="text-xs font-medium text-muted-foreground">Nội dung chuẩn đã đưa vào sổ tay</p>
            <p className="mt-1 whitespace-pre-wrap">{item.answer}</p>
          </div>
        ) : null}

        {obs ? (
          <div className="flex flex-col gap-2 rounded-lg border p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">Câu trả lời thực tế của trợ lý</span>
              <Badge variant={checksOk ? "secondary" : "destructive"}>
                {checksOk ? "Tìm đúng tài liệu mới" : "Cần kiểm tra lại"}
              </Badge>
            </div>
            <p className="whitespace-pre-wrap">{obs.answer}</p>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">Chưa chạy kiểm thử câu trả lời. Bấm nút bên dưới để chạy thử.</p>
        )}

        <Collapsible open={showDetails} onOpenChange={setShowDetails}>
          <CollapsibleTrigger render={<Button type="button" variant="outline" size="xs" className="w-fit" />}>
            <Code2 data-icon="inline-start" />
            {showDetails ? "Ẩn chi tiết kỹ thuật" : "Xem chi tiết kỹ thuật"}
            <ChevronDown className={showDetails ? "ml-1 size-3.5 rotate-180 transition-transform" : "ml-1 size-3.5 transition-transform"} />
          </CollapsibleTrigger>
          <CollapsibleContent className="mt-2 rounded-lg border bg-muted/30 p-3 text-xs">
            <div className="flex flex-col gap-2">
              <div>
                <span className="text-muted-foreground">Mã tài liệu: </span>
                <span className="font-mono break-all">{item.expected_chunk_id}</span>
              </div>
              {item.source ? (
                <div>
                  <span className="text-muted-foreground">Nguồn tham chiếu: </span>
                  <span className="break-all">{item.source}</span>
                </div>
              ) : null}
              {obs ? (
                <>
                  <div>
                    <span className="text-muted-foreground">Mô hình chạy thử: </span>
                    <span className="font-mono">{obs.model}</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant={obs.checks.approved_chunk_retrieved ? "secondary" : "destructive"}>
                      Truy hồi tài liệu: {obs.checks.approved_chunk_retrieved ? "Đạt" : "Thiếu"}
                    </Badge>
                    <Badge variant={obs.checks.no_fallback ? "secondary" : "destructive"}>
                      Trả lời trực tiếp: {obs.checks.no_fallback ? "Đạt" : "Rơi câu dự phòng"}
                    </Badge>
                  </div>
                  {obs.retrieved_chunk_ids.length > 0 ? (
                    <div className="flex flex-wrap items-center gap-1">
                      <span className="text-muted-foreground">Tài liệu kéo lên:</span>
                      {obs.retrieved_chunk_ids.map((id) => (
                        <Badge key={id} variant="outline" className="max-w-full truncate font-mono text-[10px]" title={id}>
                          {id}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                </>
              ) : null}
            </div>
          </CollapsibleContent>
        </Collapsible>

        {rev ? (
          <div className="rounded-lg border border-success/40 bg-success/5 p-3">
            <div className="flex items-center gap-2">
              <Badge variant={rev.verdict === "pass" ? "secondary" : "destructive"}>
                {rev.verdict === "pass" ? "Kết quả: Đạt chuẩn" : "Kết quả: Chưa đạt"}
              </Badge>
              <span className="text-xs text-muted-foreground">Kiểm duyệt bởi {rev.reviewer}</span>
            </div>
            <p className="mt-1 whitespace-pre-wrap">{rev.rationale}</p>
          </div>
        ) : obs ? (
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="reg-rationale">Nhận xét sau khi kiểm tra câu trả lời</FieldLabel>
              <Textarea
                id="reg-rationale"
                rows={2}
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                placeholder="Nhận xét xem trợ lý trả lời đã đúng nguồn, đầy đủ và rõ ràng chưa..."
              />
            </Field>
          </FieldGroup>
        ) : null}
      </div>

      <SheetFooter className="flex flex-wrap gap-2 border-t p-4">
        <Button variant="outline" onClick={() => void runAgent()} disabled={busy}>
          {busy ? <Spinner data-icon="inline-start" /> : <Play data-icon="inline-start" />}
          {obs ? "Chạy thử lại" : "Chạy thử trợ lý"}
        </Button>
        {obs && !rev ? (
          <>
            <Button variant="destructive" onClick={() => void submitVerdict("fail")} disabled={busy || !rationale.trim()}>
              <X data-icon="inline-start" />
              Chưa đạt
            </Button>
            <Button onClick={() => void submitVerdict("pass")} disabled={busy || !checksOk || !rationale.trim()}>
              <Check data-icon="inline-start" />
              Xác nhận Đạt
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
  initialCaseId = null,
  onCloseInitialCase,
}: {
  cases: C5RegressionCase[]
  onReload: () => void
  onError: (msg: string) => void
  initialCaseId?: string | null
  onCloseInitialCase?: () => void
}) {
  const [checking, setChecking] = React.useState(false)
  const [checkResult, setCheckResult] = React.useState<C5RegressionCheckResult | null>(null)
  const [selectedId, setSelectedId] = React.useState<string | null>(initialCaseId)
  const selected = selectedId ? cases.find((c) => c.case_id === selectedId) ?? null : null

  async function runCheck() {
    setChecking(true)
    try {
      setCheckResult(await checkC5Regressions())
      onError("")
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thể kiểm tra kho tài liệu.")
    } finally {
      setChecking(false)
    }
  }

  const rankById = Object.fromEntries((checkResult?.cases ?? []).map((r) => [r.case_id, r]))

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          Mỗi tài liệu mới được tự động tạo một bài kiểm tra lại để đảm bảo trợ lý tìm đúng và trả lời chính xác.
        </p>
        <Button variant="outline" size="sm" onClick={() => void runCheck()} disabled={checking || cases.length === 0}>
          {checking ? <Spinner data-icon="inline-start" /> : <RefreshCw data-icon="inline-start" />}
          Kiểm tra khả năng tìm tài liệu
        </Button>
      </div>

      <div className="pane overflow-hidden px-2 py-1.5">
        <Table className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead className="w-[46%]">Câu hỏi kiểm tra</TableHead>
              <TableHead className="w-36">Tìm thấy tài liệu</TableHead>
              <TableHead className="hidden w-44 md:table-cell">Đánh giá trả lời</TableHead>
              <TableHead className="w-20 text-right">Chi tiết</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {cases.map((c) => {
              const chk = rankById[c.case_id]
              return (
                <TableRow key={c.case_id} className="cursor-pointer align-top hover:bg-muted/40" onClick={() => setSelectedId(c.case_id)}>
                  <TableCell className="max-w-0 whitespace-normal">
                    <div className="line-clamp-2 font-medium">{c.question}</div>
                    {c.answer ? (
                      <div className="mt-0.5 truncate text-xs text-muted-foreground">{c.answer}</div>
                    ) : null}
                  </TableCell>
                  <TableCell>
                    {chk ? (
                      <Badge variant={chk.passed ? "secondary" : "destructive"}>
                        {chk.passed ? `Đạt (Hạng ${chk.rank})` : "Chưa tìm thấy"}
                      </Badge>
                    ) : (
                      <span className="text-xs text-muted-foreground">Chưa kiểm tra</span>
                    )}
                  </TableCell>
                  <TableCell className="hidden whitespace-normal md:table-cell">
                    {c.review ? (
                      <Badge variant={c.review.verdict === "pass" ? "secondary" : "destructive"}>
                        {c.review.verdict === "pass" ? "Đạt chuẩn" : "Chưa đạt"}
                      </Badge>
                    ) : c.observation ? (
                      <Badge variant="outline">Chờ người duyệt</Badge>
                    ) : (
                      <span className="text-xs text-muted-foreground">Chưa chạy thử</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      onClick={(e) => {
                        e.stopPropagation()
                        setSelectedId(c.case_id)
                      }}
                      aria-label="Xem bài kiểm tra"
                    >
                      <Eye />
                    </Button>
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
        {cases.length === 0 ? <p className="p-4 text-sm text-muted-foreground">Chưa có bài kiểm chứng nào. Hãy bổ sung một tài liệu mới trước.</p> : null}
      </div>

      <Sheet open={selected !== null} onOpenChange={(open) => {
        if (!open) {
          setSelectedId(null)
          if (selectedId === initialCaseId) onCloseInitialCase?.()
        }
      }}>
        {selected ? <RegressionSheet key={selected.case_id} item={selected} onReload={onReload} onError={onError} /> : null}
      </Sheet>
    </div>
  )
}
