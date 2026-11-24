import { Badge } from "@/components/ui/badge"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { CHANNEL_LABEL, OUTCOME_LABEL } from "@/lib/format"
import type { Timeline } from "@/lib/types"

const EVENT_LABEL: Record<string, string> = { objection: "Phản đối", commitment_made: "Đã hứa", sentiment: "Cảm xúc" }

function payloadText(payload: Record<string, unknown>): string {
  return Object.entries(payload)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
    .join(" · ")
}

// Past calls of the customer (episodes) with the events written at the end of each (episode_events).
export function MemoryTimeline({ timeline }: { timeline: Timeline }) {
  if (!timeline.episodes.length) {
    return (
      <Empty className="h-full">
        <EmptyHeader>
          <EmptyTitle>Chưa có lịch sử</EmptyTitle>
          <EmptyDescription>Bộ nhớ dài hạn chưa ghi cuộc nào của khách này.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }
  const bySession = new Map<string, Timeline["events"]>()
  for (const ev of timeline.events) {
    const list = bySession.get(ev.session_id) ?? []
    list.push(ev)
    bySession.set(ev.session_id, list)
  }
  return (
    <ol className="relative flex flex-col gap-5 border-l p-4 pl-6 text-sm">
      {timeline.episodes.map((ep) => (
        <li key={ep.session_id} className="relative">
          <span aria-hidden className="absolute top-1.5 -left-[1.9rem] size-2.5 rounded-full bg-primary ring-4 ring-background" />
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{ep.call_date}</span>
            <span className="text-muted-foreground">{CHANNEL_LABEL[ep.channel] ?? ep.channel}</span>
            {ep.outcome ? <Badge variant="outline">{OUTCOME_LABEL[ep.outcome] ?? ep.outcome}</Badge> : null}
          </div>
          {ep.summary ? <p className="mt-1 text-muted-foreground">{ep.summary}</p> : <p className="mt-1 text-muted-foreground italic">Chưa có tóm tắt</p>}
          {bySession.get(ep.session_id)?.length ? (
            <ul className="mt-2 flex flex-col gap-1">
              {bySession.get(ep.session_id)!.map((ev) => (
                <li key={ev.id} className="flex items-start gap-2">
                  <Badge variant="secondary" className="shrink-0 font-mono text-[11px]">
                    {EVENT_LABEL[ev.type] ?? ev.type}
                  </Badge>
                  <span className="text-xs text-muted-foreground">{payloadText(ev.payload)}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </li>
      ))}
    </ol>
  )
}
