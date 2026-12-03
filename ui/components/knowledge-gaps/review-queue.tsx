"use client"

import * as React from "react"
import { ArrowLeft, ChevronRight, CircleHelp, ClipboardList, Inbox, Package, ShieldCheck, Tag, type LucideIcon } from "lucide-react"

import { CandidateReview, type ReviewDraft } from "@/components/knowledge-gaps/candidate-review"
import { candidateSignal, isStaffProposal, questionLabel, queuePriority, staffDislikeStatus, UNCLASSIFIED_TOPIC_LABEL } from "@/components/knowledge-gaps/queue-model"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { cn } from "@/lib/utils"
import type { C5Candidate, C5KnowledgeEntry, C5TopicDefinition } from "@/lib/types"

const NO_DIRECT_FEEDBACK = new Map<string, boolean>()
const ALL_TOPICS = "all"
const UNCLASSIFIED_TOPIC = "unclassified"
const SOURCES = {
  all: "Tất cả nguồn",
  system: "Hệ thống tự ghi nhận",
  staff: "Nhân viên gửi",
} as const
const TOPIC_ICONS: Partial<Record<string, LucideIcon>> = {
  product: Package,
  price: Tag,
  policy: ClipboardList,
  health: ShieldCheck,
}

export function ReviewQueue({
  candidates,
  onReviewed,
  onPublished,
  knowledge,
  topics = [],
  groupByTopic = true,
  directFeedback = NO_DIRECT_FEEDBACK,
}: {
  candidates: C5Candidate[]
  onReviewed: (candidate: C5Candidate) => void
  onPublished: (caseId: string, entry?: C5KnowledgeEntry) => void
  knowledge?: C5KnowledgeEntry[]
  topics?: C5TopicDefinition[]
  groupByTopic?: boolean
  directFeedback?: ReadonlyMap<string, boolean>
}) {
  const [selection, setSelection] = React.useState<{ id: string; completed?: C5Candidate } | null>(null)
  const [source, setSource] = React.useState<keyof typeof SOURCES>("all")
  const [topicFilter, setTopicFilter] = React.useState("")
  const [drafts, setDrafts] = React.useState<Record<string, ReviewDraft>>({})
  const listId = React.useId()
  const listRef = React.useRef<HTMLDivElement>(null)
  const backRef = React.useRef<HTMLButtonElement>(null)
  const shown = source === "all" || !groupByTopic
    ? candidates
    : candidates.filter((candidate) => isStaffProposal(candidate) === (source === "staff"))
  const knownTopics = new Set(topics.map(({ id }) => id))
  const byTopic = new Map<string | null, C5Candidate[]>()
  if (groupByTopic) {
    const ordered = [...shown].sort((a, b) => {
      const aReported = staffDislikeStatus(a, directFeedback) === true
      const bReported = staffDislikeStatus(b, directFeedback) === true
      return Number(bReported) - Number(aReported) || queuePriority(a) - queuePriority(b)
    })
    for (const candidate of ordered) {
      const topic = candidate.topic && knownTopics.has(candidate.topic) ? candidate.topic : null
      const items = byTopic.get(topic)
      if (items) items.push(candidate)
      else byTopic.set(topic, [candidate])
    }
  }
  const topicGroups = groupByTopic
    ? [
        ...topics.map(({ id, label }) => ({ id, label, icon: TOPIC_ICONS[id] ?? Package, items: byTopic.get(id) ?? [] })),
        { id: UNCLASSIFIED_TOPIC, label: UNCLASSIFIED_TOPIC_LABEL, icon: CircleHelp, items: byTopic.get(null) ?? [] },
      ]
    : []
  const populatedTopics = new Set(candidates.map((candidate) =>
    candidate.topic && knownTopics.has(candidate.topic) ? candidate.topic : UNCLASSIFIED_TOPIC))
  const topicChoices = topicGroups.filter(({ id }) => id !== UNCLASSIFIED_TOPIC || populatedTopics.has(id))
  const activeTopic = topicChoices.find(({ id }) => id === topicFilter) ?? topicChoices[0]
    ?? { id: UNCLASSIFIED_TOPIC, label: UNCLASSIFIED_TOPIC_LABEL, icon: CircleHelp, items: [] }
  const groups = groupByTopic
    ? topicGroups.filter(({ id, items }) => items.length > 0 && id === activeTopic.id)
    : [{ id: ALL_TOPICS, label: "Ca cần rà soát", icon: undefined, items: shown }]
  const visibleCandidates = groups.flatMap(({ items }) => items)
  const first = groups.find(({ items }) => items.length)?.items[0]
  const selectedId = selection?.id
  const manualSelection = visibleCandidates.find((candidate) => candidate.id === selectedId) ?? selection?.completed
  const selected = manualSelection ?? first
  const selectedTopic = topics.find(({ id }) => id === selected?.topic)
  const detailsVisible = Boolean(manualSelection)
  const emptyMessage = !shown.length && source === "all"
    ? "Không có câu hỏi cần xử lý."
    : "Không có câu hỏi phù hợp với chủ đề và nguồn đã chọn."

  function chooseTopic(id: string) {
    setTopicFilter(id)
    setSelection(null)
    if (listRef.current) listRef.current.scrollTop = 0
  }

  function choose(id: string) {
    setSelection({ id })
    requestAnimationFrame(() => {
      const back = backRef.current
      if (back?.getClientRects().length) {
        back.scrollIntoView({ block: "nearest" })
        back.focus({ preventScroll: true })
      }
    })
  }

  function backToQueue() {
    const id = selectedId
    setSelection(null)
    requestAnimationFrame(() => {
      const button = id ? document.getElementById(`c5-queue-${id}`) : null
      const target = button ?? listRef.current
      target?.focus()
    })
  }

  function reviewed(candidate: C5Candidate) {
    setDrafts((current) => {
      const next = { ...current }
      delete next[candidate.id]
      return next
    })
    if (candidate.category !== "knowledge_gap" && candidate.id === selectedId) backToQueue()
    onReviewed(candidate)
  }

  function published(caseId: string, entry?: C5KnowledgeEntry) {
    if (selected?.id === caseId) {
      setSelection((current) => current === selection ? { id: caseId, completed: { ...selected, published: true } } : current)
    }
    onPublished(caseId, entry)
  }

  if (!selected && !groupByTopic) {
    return (
      <div className="pane flex items-center gap-3 p-5 text-sm text-muted-foreground">
        <Inbox aria-hidden="true" className="size-5 shrink-0" />
        {groupByTopic ? "Không có câu hỏi cần xử lý." : "Không có ca tư vấn cần rà soát trong danh sách."}
      </div>
    )
  }

  return (
    <div className="@container space-y-3">
      {groupByTopic ? (
        <div role="group" aria-label="Lọc câu hỏi theo chủ đề" className={cn(
          "grid grid-cols-2 gap-2 @min-[52rem]:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]",
          detailsVisible && "hidden @min-[44rem]:grid",
        )}>
          {topicChoices.map(({ id, label, icon: Icon, items }) => {
            const active = id === activeTopic.id
            return (
              <button key={id} type="button" aria-pressed={active} aria-controls={listId}
                aria-label={`${label}: ${items.length} câu hỏi`}
                onClick={() => chooseTopic(id)}
                className={cn(
                  "pane flex min-h-19 min-w-0 items-center gap-2.5 rounded-xl! px-3 py-3 text-left transition-colors outline-offset-2 hover:bg-muted/60 focus-visible:outline-2 focus-visible:outline-ring",
                  topicChoices.length % 2 === 1 && "last:col-span-2 @min-[52rem]:last:col-span-1",
                  active ? "border-primary/50! bg-primary/6! ring-1 ring-primary/15" : "text-muted-foreground",
                )}>
                <span className={cn("flex size-8 shrink-0 items-center justify-center rounded-lg", active ? "bg-primary/10 text-primary" : "bg-muted/70")}>
                  <Icon aria-hidden="true" className="size-4" />
                </span>
                <span className={cn("min-w-0 flex-1 text-xs leading-relaxed font-medium @min-[60rem]:text-sm", active && "text-foreground")}>{label}</span>
                <span className={cn("shrink-0 text-xl font-semibold tabular-nums", active ? "text-primary" : "text-foreground")}>{items.length}</span>
              </button>
            )
          })}
        </div>
      ) : null}
      <div className="pane grid min-w-0 overflow-hidden @min-[44rem]:grid-cols-[minmax(15rem,2fr)_minmax(0,3fr)]">
        <div
          id={listId}
          ref={listRef}
          tabIndex={-1}
          className={cn(
            "min-w-0 @min-[44rem]:max-h-[calc(100dvh-18rem)] @min-[44rem]:overflow-y-auto @min-[44rem]:border-r",
            detailsVisible && "hidden @min-[44rem]:block",
          )}
        >
          {groupByTopic ? (
            <div className="sticky top-0 z-10 space-y-2.5 border-b bg-background/95 px-3.5 py-3 backdrop-blur-sm">
              <div className="flex min-w-0 items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">{activeTopic.label}</h2>
                <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{visibleCandidates.length} câu hỏi</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-muted-foreground">Nguồn ghi nhận</span>
                <Select items={SOURCES} value={source} onValueChange={(value) => {
                  if (!value) return
                  setSource(value)
                  setSelection(null)
                  if (listRef.current) listRef.current.scrollTop = 0
                }}>
                  <SelectTrigger size="sm" className="w-auto min-w-0" aria-label="Lọc theo nguồn ghi nhận">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(SOURCES).map(([key, label]) => (
                      <SelectItem key={key} value={key}>{label}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
          ) : null}
          {!visibleCandidates.length ? <p role="status" className="px-3.5 py-6 text-sm text-muted-foreground">{emptyMessage}</p> : null}
          {groups.map(({ id, label, items }) => (
            <section key={id} aria-label={label} className="border-b last:border-b-0">
              <ul>
                {items.map((candidate) => {
                  const reported = staffDislikeStatus(candidate, directFeedback)
                  return <li key={candidate.id} className="border-t">
                    <button
                      type="button"
                      id={`c5-queue-${candidate.id}`}
                      aria-current={candidate.id === selected?.id ? "true" : undefined}
                      className={cn(
                        "flex w-full items-center gap-2 border-l-2 border-transparent px-3.5 py-3.5 text-left outline-offset-[-3px] hover:bg-muted/65 focus-visible:outline-2 focus-visible:outline-ring",
                        candidate.id === selected?.id && "@min-[44rem]:border-primary @min-[44rem]:bg-primary/8",
                      )}
                      onClick={() => choose(candidate.id)}
                    >
                      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                        <span className="text-sm leading-relaxed font-medium wrap-anywhere">{questionLabel(candidate)}</span>
                        <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                          {groupByTopic ? (
                            <Badge
                              variant={reported ? "destructive" : "outline"}
                              className={reported ? undefined : "bg-muted/60 text-muted-foreground"}
                            >
                              {reported === true ? "Có 👎 từ nhân viên" : reported === false ? "Chưa có 👎" : "Chưa xác minh 👎"}
                            </Badge>
                          ) : null}
                          <span>{groupByTopic ? SOURCES[isStaffProposal(candidate) ? "staff" : "system"] : candidateSignal(candidate)}</span>
                        </span>
                      </span>
                      <ChevronRight aria-hidden="true" className="size-4 shrink-0 text-muted-foreground @min-[44rem]:hidden" />
                    </button>
                  </li>
                })}
              </ul>
            </section>
          ))}
        </div>
        <div className={cn("min-w-0", !detailsVisible && "hidden @min-[44rem]:block")}>
          <div className="border-b px-2 py-1 @min-[44rem]:hidden">
            <Button ref={backRef} variant="ghost" size="sm" onClick={backToQueue}>
              <ArrowLeft data-icon="inline-start" /> Về danh sách
            </Button>
          </div>
          {selected ? <CandidateReview
            key={selected.id}
            candidate={selected}
            topic={groupByTopic ? selectedTopic ?? null : undefined}
            knowledgeEntry={knowledge?.find((entry) => entry.case_id === selected.id)}
            savedDraft={drafts[selected.id]}
            onDraftChange={(draft) => setDrafts((current) => ({ ...current, [selected.id]: draft }))}
            onReviewed={reviewed}
            onPublished={published}
          /> : <div className="flex min-h-72 flex-col items-center justify-center gap-3 p-6 text-center text-muted-foreground">
            <Inbox aria-hidden="true" className="size-8" />
            <p className="text-sm">Chọn một chủ đề có câu hỏi để bắt đầu xử lý.</p>
          </div>}
        </div>
      </div>
    </div>
  )
}
