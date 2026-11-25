"use client"

import * as React from "react"
import { RefreshCw } from "lucide-react"

import { CandidatesTab } from "@/components/knowledge-gaps/candidates-tab"
import { LessonsTab } from "@/components/knowledge-gaps/lessons-tab"
import { QaTicketsTab } from "@/components/knowledge-gaps/qa-tickets-tab"
import { RegressionTab } from "@/components/knowledge-gaps/regression-tab"
import { RoundsTab } from "@/components/knowledge-gaps/rounds-tab"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ApiError, getC5Summary, listC5Candidates, listC5Regressions, listC5Rounds, listQaTickets } from "@/lib/api"
import type { C5Candidate, C5PublishResult, C5RegressionCase, C5RoundsResponse, C5Summary, QaTicket, QaTicketSummary } from "@/lib/types"

const SCOPE_ITEMS = {
  actionable: "Ưu tiên xử lý",
  all: "Toàn bộ dữ liệu",
} as const

type Data = {
  summary: C5Summary
  candidates: C5Candidate[]
  regressions: C5RegressionCase[]
  rounds: C5RoundsResponse
  qa: { tickets: QaTicket[]; summary: QaTicketSummary }
}

function Tile({ label, value, hint }: { label: string; value: React.ReactNode; hint?: React.ReactNode }) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-2xl tabular-nums">{value}</CardTitle>
      </CardHeader>
      {hint ? <CardContent className="text-xs text-muted-foreground">{hint}</CardContent> : null}
    </Card>
  )
}

export function KnowledgeGapsScreen() {
  const [data, setData] = React.useState<Data | null>(null)
  const [scope, setScope] = React.useState<"actionable" | "all">("actionable")
  const [error, setError] = React.useState<string | null>(null)
  const [notice, setNotice] = React.useState<string | null>(null)
  const [reloads, setReloads] = React.useState(0)

  React.useEffect(() => {
    let cancelled = false
    Promise.all([getC5Summary(scope), listC5Candidates({ scope }), listC5Regressions(), listC5Rounds(), listQaTickets()])
      .then(([summary, cand, regressions, rounds, qa]) => {
        if (!cancelled) {
          setData({ summary, candidates: cand.candidates, regressions, rounds, qa })
          setError(null)
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError(e instanceof ApiError ? e.message : "Không kết nối được C.5 trên gateway.")
        }
      })
    return () => {
      cancelled = true
    }
  }, [reloads, scope])

  function handlePublished(res: C5PublishResult) {
    setNotice(
      res.indexed
        ? `Đã publish ${res.chunk_id} và index nóng vào Qdrant (${res.points ?? "?"} chunks).`
        : `Đã publish ${res.chunk_id} (${res.doc_path}).`,
    )
    setReloads((n) => n + 1)
  }

  return (
    <ScrollArea className="min-h-0 min-w-0 flex-1">
      <div className="mx-auto flex w-full min-w-0 max-w-7xl flex-col gap-4 p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h1 className="text-xl font-semibold tracking-tight">Quản lý Kiến thức &amp; Chất lượng tư vấn</h1>
            <p className="mt-0.5 text-sm text-muted-foreground">
              Theo dõi các câu hỏi khách còn thiếu thông tin và rà soát những tình huống trợ lý trả lời chưa trọn vẹn.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Select items={SCOPE_ITEMS} value={scope} onValueChange={(v) => setScope((v as "actionable" | "all") ?? "actionable")}>
              <SelectTrigger className="w-44 min-w-0" aria-label="Phạm vi hiển thị candidate">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {Object.entries(SCOPE_ITEMS).map(([k, label]) => (
                    <SelectItem key={k} value={k}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
            <Button variant="ghost" size="icon-sm" onClick={() => setReloads((n) => n + 1)} aria-label="Tải lại">
              <RefreshCw />
            </Button>
          </div>
        </div>

        {error ? <p className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{error}</p> : null}
        {notice ? <p className="rounded-lg border border-success/40 bg-success/5 p-3 text-sm">{notice}</p> : null}

        {!data ? (
          <div className="grid gap-3 md:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-24" />
            ))}
          </div>
        ) : (
          <>
            <div className="grid gap-3 md:grid-cols-4">
              <Tile
                label="Cần xem xét"
                value={data.summary.gaps.pending}
                hint={`Trên tổng ${data.summary.calls.total} cuộc gọi đã ghi nhận`}
              />
              <Tile
                label="Đã phân loại"
                value={data.summary.gaps.reviewed}
                hint={`${
                  data.summary.gaps.by_category.knowledge_gap + (data.summary.gaps.by_category.handoff ?? 0)
                } thiếu thông tin, ${data.summary.gaps.by_category.tool} lỗi tra cứu`}
              />
              <Tile
                label="Đã cập nhật vào sổ tay"
                value={data.summary.gaps.published}
                hint="Tự động đồng bộ vào kho tìm kiếm"
              />
              <Tile
                label="Đánh giá chất lượng"
                value={`${data.summary.regressions.passed}/${data.summary.regressions.total} đạt`}
                hint={`${data.summary.feedback.up} hài lòng, ${data.summary.feedback.down} cần cải thiện`}
              />
            </div>

            <Tabs defaultValue="candidates" className="w-full min-w-0">
              <TabsList className="max-w-full flex-wrap">
                <TabsTrigger value="candidates">Bổ sung kiến thức ({data.candidates.length})</TabsTrigger>
                <TabsTrigger value="qa">Phiếu kiểm tra chất lượng ({data.qa.summary.total})</TabsTrigger>
                <TabsTrigger value="regression">Kiểm chứng câu trả lời ({data.regressions.length})</TabsTrigger>
                <TabsTrigger value="rounds">Kết quả đối chứng ({data.rounds.rounds.length})</TabsTrigger>
                <TabsTrigger value="lessons">Bài học sau cuộc gọi</TabsTrigger>
              </TabsList>
              <TabsContent value="candidates" className="min-w-0">
                <CandidatesTab
                  candidates={data.candidates}
                  onReload={() => setReloads((n) => n + 1)}
                  onPublished={handlePublished}
                  onError={(msg) => setError(msg || null)}
                />
              </TabsContent>
              <TabsContent value="qa" className="min-w-0">
                <QaTicketsTab
                  tickets={data.qa.tickets}
                  summary={data.qa.summary}
                  onReload={() => setReloads((n) => n + 1)}
                  onNotice={(msg) => setNotice(msg || null)}
                  onError={(msg) => setError(msg || null)}
                />
              </TabsContent>
              <TabsContent value="regression" className="min-w-0">
                <RegressionTab
                  cases={data.regressions}
                  onReload={() => setReloads((n) => n + 1)}
                  onError={(msg) => setError(msg || null)}
                />
              </TabsContent>
              <TabsContent value="rounds" className="min-w-0">
                <RoundsTab data={data.rounds} />
              </TabsContent>
              <TabsContent value="lessons">
                <LessonsTab />
              </TabsContent>
            </Tabs>
          </>
        )}
      </div>
    </ScrollArea>
  )
}
