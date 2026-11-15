import { AlertTriangle } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Separator } from "@/components/ui/separator"
import { CHANNEL_LABEL, OUTCOME_LABEL, ms, vnd } from "@/lib/format"
import type { CallBrief } from "@/lib/types"

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-1.5">
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{title}</h3>
      {children}
    </section>
  )
}

// profile_facts values are {value, observed_at, stale} from long-term memory; older briefs may hold plain values.
function FactValue({ value }: { value: unknown }) {
  if (value && typeof value === "object" && "value" in value) {
    const v = value as { value: unknown; observed_at?: string; stale?: boolean }
    return (
      <span className="flex flex-wrap items-center gap-1.5">
        <span>{String(v.value)}</span>
        {v.observed_at ? <span className="text-xs text-muted-foreground">{v.observed_at}</span> : null}
        {v.stale ? <Badge variant="destructive">cũ</Badge> : null}
      </span>
    )
  }
  return <span>{typeof value === "object" && value !== null ? JSON.stringify(value) : String(value)}</span>
}

function Chips({ items, variant = "secondary" }: { items: string[]; variant?: "secondary" | "outline" | "destructive" }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {[...new Set(items)].map((it) => (
        <Badge key={it} variant={variant}>
          {it}
        </Badge>
      ))}
    </div>
  )
}

// Call Brief as `start_call` returns it (BTC call_brief.schema.json). Fields that are missing stay hidden.
export function CallBriefPanel({ brief }: { brief: CallBrief }) {
  if (!brief || Object.keys(brief).length === 0) {
    return (
      <Empty className="h-full">
        <EmptyHeader>
          <EmptyTitle>Chưa có Call Brief</EmptyTitle>
          <EmptyDescription>Khách mới hoặc chưa nhận diện được. Brief hiện ngay khi khách quen gọi lại.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }
  const facts = Object.entries(brief.profile_facts ?? {})
  const last = brief.last_session
  return (
    <div className="flex flex-col gap-4 p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        {brief.is_returning ? <Badge>Khách quay lại</Badge> : <Badge variant="outline">Lần đầu</Badge>}
        {typeof brief.n_previous_sessions === "number" ? <Badge variant="outline">{brief.n_previous_sessions} cuộc trước</Badge> : null}
        {typeof brief.latency_ms === "number" ? <Badge variant="outline">brief {ms(brief.latency_ms)}</Badge> : null}
      </div>
      {brief.stale_warnings?.length ? (
        <div className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-2.5 text-destructive">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <ul className="flex flex-col gap-0.5">
            {brief.stale_warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {brief.suggested_opening ? (
        <Section title="Câu mở đầu gợi ý">
          <p className="rounded-lg bg-muted p-2.5 italic">“{brief.suggested_opening}”</p>
        </Section>
      ) : null}
      {last ? (
        <Section title="Lần trước">
          <p>
            {last.date ? <span className="font-medium">{last.date}</span> : null}
            {last.channel ? <span className="text-muted-foreground"> · {CHANNEL_LABEL[last.channel] ?? last.channel}</span> : null}
            {last.outcome ? <Badge variant="outline" className="ml-2">{OUTCOME_LABEL[last.outcome] ?? last.outcome}</Badge> : null}
          </p>
          {last.summary ? <p className="text-muted-foreground">{last.summary}</p> : null}
        </Section>
      ) : null}
      {brief.products_advised?.length ? (
        <Section title="Sản phẩm đã tư vấn">
          <ul className="flex flex-col gap-1.5">
            {brief.products_advised.map((p) => (
              <li key={p.sku} className="rounded-lg border p-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{p.name ?? p.sku}</span>
                  {typeof p.price_quoted_vnd === "number" ? <span className="tabular-nums">{vnd(p.price_quoted_vnd)}</span> : null}
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                  <span className="font-mono">{p.sku}</span>
                  {p.quoted_on ? <span>· báo {p.quoted_on}</span> : null}
                  {p.promo_code ? (
                    <Badge variant={p.promo_still_active === false ? "destructive" : "secondary"}>
                      {p.promo_code}
                      {p.promo_still_active === false ? " · hết hạn" : ""}
                    </Badge>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {brief.orders?.length ? (
        <Section title="Đơn hàng">
          <ul className="flex flex-col gap-1">
            {brief.orders.map((o, i) => (
              <li key={o.order_id ?? i} className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs">{o.order_id}</span>
                <span className="text-muted-foreground">{o.variant_sku}</span>
                {o.status ? <Badge variant="outline">{o.status}</Badge> : null}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {facts.length ? (
        <Section title="Đã biết về khách">
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
            {facts.map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="font-mono text-xs text-muted-foreground">{k}</dt>
                <dd>
                  <FactValue value={v} />
                </dd>
              </div>
            ))}
          </dl>
        </Section>
      ) : null}
      {brief.must_not_ask?.length ? (
        <Section title="Không hỏi lại">
          <Chips items={brief.must_not_ask} variant="outline" />
        </Section>
      ) : null}
      {brief.open_blockers?.length ? (
        <Section title="Rào cản còn mở">
          <Chips items={brief.open_blockers} />
        </Section>
      ) : null}
      {brief.open_questions?.length ? (
        <Section title="Câu hỏi còn mở">
          <ul className="list-disc pl-5">
            {brief.open_questions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
        </Section>
      ) : null}
      {brief.suggested_next_action ? (
        <>
          <Separator />
          <Section title="Việc nên làm">
            <p>{brief.suggested_next_action}</p>
          </Section>
        </>
      ) : null}
    </div>
  )
}
