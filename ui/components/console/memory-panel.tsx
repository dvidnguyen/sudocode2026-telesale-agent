"use client"

import { Badge } from "@/components/ui/badge"
import { EndCallSummary } from "@/components/conversations/end-call-summary"
import type { CustomerDetail, MemFact } from "@/lib/console"
import type { EndCallResult, TraceRow } from "@/lib/types"

const show = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v))

function Facts({ facts, before }: { facts: MemFact[]; before?: MemFact[] }) {
  if (!facts.length) return <p className="text-xs text-muted-foreground">Chưa có fact nào.</p>
  const old = new Map((before ?? []).map((f) => [f.key, show(f.value)]))
  return (
    <ul className="flex flex-col gap-1 text-xs">
      {facts.map((f) => {
        const prev = old.get(f.key)
        const tag = before ? (prev === undefined ? "mới" : prev !== show(f.value) ? "đổi" : null) : null
        return (
          <li key={f.key} className="flex items-start gap-2">
            <span className="font-mono text-foreground/70">{f.key}</span>
            <span className="min-w-0 flex-1 break-words font-mono">{show(f.value)}</span>
            {tag ? <Badge variant={tag === "mới" ? "default" : "secondary"}>{tag}</Badge> : null}
          </li>
        )
      })}
    </ul>
  )
}

// What the call knows and writes: profile before, facts noted each turn (observe step), end-of-call writes, profile after.
export function MemoryPanel({ before, after, notes, result }: { before: CustomerDetail | null; after: CustomerDetail | null; notes: TraceRow[]; result: EndCallResult | null }) {
  return (
    <div className="flex flex-col gap-5 p-3">
      <section className="flex flex-col gap-1.5">
        <h3 className="text-sm font-medium">1. Hồ sơ trước cuộc gọi</h3>
        {before ? <Facts facts={before.facts} /> : <p className="text-xs text-muted-foreground">Khách mới, chưa có hồ sơ.</p>}
      </section>
      <section className="flex flex-col gap-1.5">
        <h3 className="text-sm font-medium">2. Ghi nhận trong cuộc (chưa vào memory dài hạn)</h3>
        {notes.some((n) => n.facts && Object.keys(n.facts).length) ? (
          notes.map((n) =>
            n.facts && Object.keys(n.facts).length ? (
              <div key={n.turn} className="flex flex-col gap-1">
                <Badge variant="outline" className="w-fit">Lượt {n.turn}{n.intent ? ` · ${n.intent}` : ""}</Badge>
                <Facts facts={Object.entries(n.facts).map(([key, value]) => ({ key, value }))} />
              </div>
            ) : null,
          )
        ) : (
          <p className="text-xs text-muted-foreground">Chưa có fact nào từ các lượt (observe chạy sau mỗi lượt).</p>
        )}
      </section>
      <section className="flex flex-col gap-1.5">
        <h3 className="text-sm font-medium">3. Khi kết thúc cuộc gọi</h3>
        {result ? <div className="-mx-3 -mb-1"><EndCallSummary result={result} /></div> : <p className="text-xs text-muted-foreground">Bấm “Kết thúc & ghi memory” để consolidate vào Postgres.</p>}
      </section>
      <section className="flex flex-col gap-1.5">
        <h3 className="text-sm font-medium">4. Hồ sơ sau (so với trước)</h3>
        {result && after ? <Facts facts={after.facts} before={before?.facts ?? []} /> : <p className="text-xs text-muted-foreground">Hiện sau khi kết thúc cuộc gọi.</p>}
      </section>
    </div>
  )
}
