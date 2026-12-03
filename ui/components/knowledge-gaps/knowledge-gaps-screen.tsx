"use client"

import * as React from "react"
import { RefreshCw } from "lucide-react"

import { LessonsTab } from "@/components/knowledge-gaps/lessons-tab"
import { isInKnowledgeQueue, isStaffProposal } from "@/components/knowledge-gaps/queue-model"
import { RegressionTab } from "@/components/knowledge-gaps/regression-tab"
import { ReviewHistory } from "@/components/knowledge-gaps/review-history"
import { ReviewQueue } from "@/components/knowledge-gaps/review-queue"
import { RoundsTab } from "@/components/knowledge-gaps/rounds-tab"
import { RulesTab } from "@/components/knowledge-gaps/rules-tab"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ApiError, getC5CandidateContext, getC5Rules, listC5Candidates, listC5KnowledgeChecks, listC5Regressions, listC5Rounds } from "@/lib/api"
import type { C5Candidate, C5KnowledgeCheck, C5KnowledgeEntry, C5RegressionCase, C5RoundsResponse, C5Rules } from "@/lib/types"

type Result<T> = { data: T; error?: undefined } | { data?: undefined; error: string }
type Data = {
  actionable: Result<C5Candidate[]>
  rules: Result<C5Rules>
  directFeedback: ReadonlyMap<string, boolean>
  all: Result<C5Candidate[]>
  tests: Result<C5RegressionCase[]>
  knowledge: Result<C5KnowledgeEntry[]>
  rounds: Result<C5RoundsResponse>
}

const EMPTY_DIRECT_FEEDBACK = new Map<string, boolean>()

async function directStaffFeedback(candidates: C5Candidate[]) {
  // Trace can also create a UI proposal. Only a feedback record linked to this case proves a downvote.
  const proposals = candidates.filter((candidate) => isStaffProposal(candidate) &&
    isInKnowledgeQueue(candidate) && !candidate.group?.staff_reported)
  const feedback = new Map<string, boolean>()
  for (let i = 0; i < proposals.length; i += 8) {
    const batch = await Promise.allSettled(proposals.slice(i, i + 8).map(async ({ id }) => {
      const context = await getC5CandidateContext(id)
      if (context.available) {
        const disliked = context.turns.some(({ feedback }) => feedback?.proposed_case_id === id)
        return { id, disliked }
      }
    }))
    for (const result of batch) {
      if (result.status === "fulfilled" && result.value) feedback.set(result.value.id, result.value.disliked)
    }
  }
  return feedback
}

async function load<T>(request: Promise<T>, fallback: string): Promise<Result<T>> {
  try {
    return { data: await request }
  } catch (error) {
    return { error: error instanceof ApiError ? error.message : fallback }
  }
}

function SectionError({ message }: { message?: string }) {
  return message ? <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{message}</p> : null
}

export function KnowledgeGapsScreen() {
  const [data, setData] = React.useState<Data | null>(null)
  const [view, setView] = React.useState("queue")
  const [measurementView, setMeasurementView] = React.useState("rounds")
  const [testSelection, setTestSelection] = React.useState<{ id: string; request: number } | null>(null)
  const [reloads, setReloads] = React.useState(0)
  const [error, setError] = React.useState("")
  const [notice, setNotice] = React.useState("")

  React.useEffect(() => {
    let cancelled = false
    Promise.all([
      load(listC5Candidates({ limit: 500 }).then((result) => result.candidates), "Không tải được hàng đợi."),
      load(getC5Rules(), "Không tải được bộ luật C.5."),
      load(listC5Candidates({ scope: "all", limit: 500 }).then((result) => result.candidates), "Không tải được toàn bộ câu hỏi."),
      load(listC5Regressions(), "Không tải được các ca kiểm thử."),
      load(listC5KnowledgeChecks(), "Không tải được kết quả kiểm tra gần đây."),
      load(listC5Rounds(), "Không tải được kết quả đo."),
    ]).then(async ([actionable, rules, all, tests, knowledge, rounds]) => {
      if (cancelled) return
      setData({ actionable, rules, directFeedback: EMPTY_DIRECT_FEEDBACK, all, tests, knowledge, rounds })
      const directFeedback = await directStaffFeedback(actionable.data ?? [])
      if (!cancelled && directFeedback.size) setData((current) => current && { ...current, directFeedback })
    })
    return () => { cancelled = true }
  }, [reloads])

  function reload() {
    setReloads((count) => count + 1)
  }

  function updateCandidate(id: string, update: (candidate: C5Candidate) => C5Candidate) {
    function replace(result: Result<C5Candidate[]>): Result<C5Candidate[]> {
      return result.data ? { data: result.data.map((candidate) => candidate.id === id ? update(candidate) : candidate) } : result
    }
    setData((current) => current && { ...current, all: replace(current.all), actionable: replace(current.actionable) })
    reload()
  }

  function reviewed(candidate: C5Candidate) {
    updateCandidate(candidate.id, () => candidate)
    setNotice(candidate.category === "knowledge_gap" ? "" : "Đã lưu quyết định xử lý.")
  }

  function published(caseId: string, entry?: C5KnowledgeEntry) {
    if (entry) setData((current) => current && {
      ...current,
      knowledge: { data: [entry, ...(current.knowledge.data ?? []).filter((item) => item.case_id !== caseId)] },
    })
    updateCandidate(caseId, (candidate) => ({ ...candidate, published: true }))
  }

  function inspect(caseId: string) {
    setTestSelection((previous) => ({ id: caseId, request: (previous?.request ?? 0) + 1 }))
    setMeasurementView("tests")
    setView("measurement")
  }

  function checked(caseId: string, check: C5KnowledgeCheck) {
    setData((current) => current?.knowledge.data ? {
      ...current,
      knowledge: { data: current.knowledge.data.map((entry) => entry.case_id === caseId ? { ...entry, test: check } : entry) },
    } : current)
    reload()
  }

  const actionable = data?.actionable.data ?? []
  const all = data?.all.data ?? actionable
  const queued = actionable.filter(isInKnowledgeQueue)

  return (
    <ScrollArea className="min-h-0 min-w-0 flex-1">
      <div className="mx-auto flex w-full max-w-7xl min-w-0 flex-col gap-4 px-3 pt-2 pb-6 sm:px-5">
        <header className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">Lỗ hổng kiến thức</h1>
            <p className="mt-1 text-sm text-muted-foreground">Duyệt lỗ hổng và bổ sung tài liệu vào kho tri thức.</p>
          </div>
          <Button variant="outline" size="icon-sm" onClick={() => { setError(""); setNotice(""); reload() }} aria-label="Tải lại">
            <RefreshCw />
          </Button>
        </header>

        <SectionError message={error} />
        {notice ? <p role="status" className="rounded-lg border border-success/35 bg-success/5 p-3 text-sm">{notice}</p> : null}

        <Tabs value={view} onValueChange={setView} className="min-w-0 gap-4">
          <TabsList aria-label="Công việc về kiến thức" variant="line" className="h-auto! max-w-full flex-wrap justify-start gap-x-3 gap-y-1">
            <TabsTrigger value="queue" className="min-h-9 flex-none">Cần xử lý {data?.actionable.data ? <span className="text-xs tabular-nums">{queued.length}</span> : null}</TabsTrigger>
            <TabsTrigger value="lessons" className="min-h-9 flex-none">Bài học sau cuộc gọi</TabsTrigger>
            <TabsTrigger value="history" className="min-h-9 flex-none">Lịch sử</TabsTrigger>
            <TabsTrigger value="measurement" className="min-h-9 flex-none">Kết quả đo</TabsTrigger>
            <TabsTrigger value="rules" className="min-h-9 flex-none">Quy tắc ghi nhận</TabsTrigger>
          </TabsList>
          {!data ? <Skeleton className="h-64 w-full" aria-label="Đang tải dữ liệu" /> : (
            <>
              <TabsContent value="queue" keepMounted className="min-w-0 space-y-3">
                <SectionError message={data.actionable.error} />
                <SectionError message={data.rules.error} />
                {data.actionable.data ? (
                  <ReviewQueue candidates={queued} topics={data.rules.data?.topics} directFeedback={data.directFeedback}
                    knowledge={data.knowledge.data} onReviewed={reviewed} onPublished={published} />
                ) : null}
              </TabsContent>
              <TabsContent value="lessons"><LessonsTab /></TabsContent>
              <TabsContent value="history" className="min-w-0 space-y-3">
                <SectionError message={data.all.error} />
                <SectionError message={data.tests.error} />
                <SectionError message={data.knowledge.error} />
                {data.all.data || data.actionable.data || data.tests.data || data.knowledge.data ? (
                  <ReviewHistory candidates={all} tests={data.tests.data ?? []} knowledge={data.knowledge.data ?? []}
                    onInspect={inspect} onChecked={checked} />
                ) : null}
              </TabsContent>
              <TabsContent value="measurement" className="min-w-0">
                <Tabs value={measurementView} onValueChange={setMeasurementView} className="min-w-0 gap-3">
                  <TabsList aria-label="Dữ liệu đánh giá" className="h-auto! max-w-full flex-wrap justify-start">
                    <TabsTrigger value="rounds">So sánh hai vòng</TabsTrigger>
                    <TabsTrigger value="tests">Ca kiểm thử {data.tests.data?.length ?? ""}</TabsTrigger>
                  </TabsList>
                  <TabsContent value="rounds">
                    <SectionError message={data.rounds.error} />
                    {data.rounds.data ? <RoundsTab data={data.rounds.data} /> : null}
                  </TabsContent>
                  <TabsContent value="tests">
                    <SectionError message={data.tests.error} />
                    {data.tests.data ? (
                      <RegressionTab key={testSelection?.request} cases={data.tests.data} initialCaseId={testSelection?.id}
                        onReload={reload} onError={setError} onCloseInitialCase={() => setTestSelection(null)} />
                    ) : null}
                  </TabsContent>
                </Tabs>
              </TabsContent>
              <TabsContent value="rules" keepMounted className="min-w-0 space-y-3">
                <SectionError message={data.rules.error} />
                {data.rules.data ? (
                  <RulesTab rules={data.rules.data} onSaved={(rules) => {
                    setData((current) => current && { ...current, rules: { data: rules } })
                    reload()
                  }} />
                ) : null}
              </TabsContent>
            </>
          )}
        </Tabs>
      </div>
    </ScrollArea>
  )
}
