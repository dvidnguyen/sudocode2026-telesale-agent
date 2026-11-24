"use client"

import { Badge } from "@/components/ui/badge"
import { ms } from "@/lib/format"
import { NODE_LABEL, type Step } from "@/lib/console"

export type TurnSteps = { turn: number; text: string; steps: Step[]; done: boolean; total_ms?: number }

function detail(step: Step): [string, string][] {
  return Object.entries(step)
    .filter(([k]) => k !== "node" && k !== "ms" && k !== "at_ms").map(([k, v]): [string, string] => [k, typeof v === "string" ? v : JSON.stringify(v)])
}

// Live list of the graph nodes each customer turn went through (perceive → retrieve → route → turn → tools ⇄ agent → guard).
export function StepsPanel({ turns }: { turns: TurnSteps[] }) {
  if (!turns.length) return <p className="p-4 text-sm text-muted-foreground">Gửi một câu để xem hệ thống đi qua từng bước.</p>
  return (
    <div className="flex flex-col gap-4 p-3">
      {[...turns].reverse().map((t) => (
        <section key={t.turn} className="flex flex-col gap-2">
          <header className="flex items-center gap-2 text-xs">
            <Badge variant="secondary">Lượt {t.turn}</Badge>
            <span className="min-w-0 flex-1 truncate text-muted-foreground">“{t.text}”</span>
            <span className="font-mono">{t.done ? ms(t.total_ms ?? null) : "đang chạy…"}</span>
          </header>
          <ol className="flex flex-col gap-1.5 border-l pl-3">
            {t.steps.map((s, i) => (
              <li key={i} className="flex flex-col gap-0.5 text-xs">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{NODE_LABEL[s.node] ?? s.node}</span>
                  <span className="font-mono text-muted-foreground">{s.ms} ms</span>
                </div>
                {detail(s).map(([k, v]) => (
                  <p key={k} className="break-words font-mono text-[11px] text-muted-foreground">
                    <span className="text-foreground/70">{k}</span> {v}
                  </p>
                ))}
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
  )
}
