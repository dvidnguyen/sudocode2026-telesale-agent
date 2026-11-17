import Link from "next/link"

import { Badge } from "@/components/ui/badge"
import { OUTCOME_LABEL } from "@/lib/format"
import type { EndCallResult } from "@/lib/types"

function writeText(w: Record<string, unknown>): string {
  return Object.entries(w)
    .filter(([k, v]) => !k.startsWith("_") && v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
    .join(" · ")
}

// What `end_call` wrote into long-term memory (ConsolidateResult) plus C.5 candidate status.
export function EndCallSummary({ result }: { result: EndCallResult }) {
  return (
    <div className="flex flex-col gap-2 border-t bg-muted/40 p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">Cuộc gọi đã kết thúc</span>
        {result.outcome ? <Badge>{OUTCOME_LABEL[result.outcome] ?? result.outcome}</Badge> : null}
        <Badge variant={result.written ? "secondary" : "outline"}>{result.written ? `ghi bộ nhớ · ${result.writes.length} writes` : "không ghi bộ nhớ"}</Badge>
        {result.deleted ? <Badge variant="destructive">đã xoá dữ liệu khách</Badge> : null}
        {result.written ? <Badge variant={result.summary_ok ? "outline" : "destructive"}>{result.summary_ok ? "tóm tắt ok" : "tóm tắt chờ"}</Badge> : null}
        {result.c5 ? (
          result.c5.status === "restricted" ? (
            <Badge variant="destructive">C.5: restricted (QT-06)</Badge>
          ) : (
            <Link href="/knowledge-gaps">
              <Badge variant={result.c5.candidates > 0 ? "default" : "outline"} className="hover:opacity-90">
                {result.c5.candidates > 0 ? `C.5: ${result.c5.candidates} candidate → duyệt` : `C.5: ${result.c5.status}`}
              </Badge>
            </Link>
          )
        ) : null}
      </div>
      {result.writes.length ? (
        <ul className="flex max-h-40 flex-col gap-1 overflow-auto text-xs text-muted-foreground">
          {result.writes.map((w, i) => (
            <li key={i} className="font-mono">
              {writeText(w)}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
