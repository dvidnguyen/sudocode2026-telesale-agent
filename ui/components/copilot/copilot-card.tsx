"use client"

import * as React from "react"
import { Check, RefreshCw, Send, Sparkles, TriangleAlert, X } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { checkReply } from "@/lib/api"
import type { CopilotFinding, CopilotPending } from "@/lib/types"
import { cn } from "@/lib/utils"

const HINTS = ["Ngắn hơn", "Nhẹ nhàng hơn", "Nêu rõ giá và khuyến mãi"]
const CHECK_DELAY_MS = 500

function FindingList({ findings }: { findings: CopilotFinding[] }) {
  return (
    <ul className="flex flex-col gap-1.5">
      {findings.map((f) => (
        <li key={f.kind} className={cn("flex gap-2 text-xs", f.severity === "error" ? "text-destructive" : "text-muted-foreground")}>
          <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span>
            {f.message} {f.suggestion}
            {f.source ? (
              <Tooltip>
                <TooltipTrigger render={<span className="ml-1 cursor-help underline decoration-dotted" />}>{f.source.chunk_id}</TooltipTrigger>
                <TooltipContent className="max-w-80">{f.source.excerpt}</TooltipContent>
              </Tooltip>
            ) : null}
          </span>
        </li>
      ))}
    </ul>
  )
}

// Copilot mode: what the agent drafted for the open turn. The staff member sends it, edits it, asks for another draft,
// or approves the action the agent wants to take. Nothing reaches the customer before `onSend`.
export function CopilotCard({
  sessionId,
  pending,
  busy,
  onSend,
  onRewrite,
  onDecide,
}: {
  sessionId: string
  pending: CopilotPending
  busy: boolean
  onSend: (text: string, acknowledged: boolean) => void
  onRewrite: (hint: string) => void
  onDecide: (approve: boolean, reason: string) => void
}) {
  const draft = pending.fallback ? "" : pending.text
  const [text, setText] = React.useState(draft)
  const [hint, setHint] = React.useState("")
  // `for` = the text these findings belong to: anything else has not been checked yet.
  const [checked, setChecked] = React.useState<{ for: string; findings: CopilotFinding[] } | null>(null)
  const line = text.trim()

  React.useEffect(() => {
    if (!line) return
    let cancelled = false
    const timer = setTimeout(() => {
      checkReply(sessionId, line)
        .then((r) => !cancelled && setChecked({ for: line, findings: r.findings }))
        .catch(() => !cancelled && setChecked({ for: line, findings: [] })) // the gateway checks again on send
    }, CHECK_DELAY_MS)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [line, sessionId])

  const ready = checked?.for === line
  const findings = ready ? checked.findings : []
  const wrong = findings.some((f) => f.severity === "error")

  return (
    <div className="flex flex-col gap-3 border-t bg-background p-3">
      {pending.kind === "action" ? (
        <div className="flex flex-col gap-2 rounded-lg border p-3">
          <p className="flex items-center gap-1.5 text-sm font-medium">
            <Sparkles className="size-4" aria-hidden /> Agent đề xuất thao tác, chưa thực hiện
          </p>
          {pending.actions.map((a) => (
            <div key={a.id} className="flex flex-col gap-1">
              <Badge variant="secondary">{a.label}</Badge>
              <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-3 gap-y-0.5 text-xs">
                {a.fields.map((f) => (
                  <React.Fragment key={f.key}>
                    <dt className="text-muted-foreground">{f.label}</dt>
                    <dd className="break-words">{f.value}</dd>
                  </React.Fragment>
                ))}
              </dl>
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" onClick={() => onDecide(true, "")} disabled={busy}>
              {busy ? <Spinner data-icon="inline-start" /> : <Check data-icon="inline-start" />}
              Duyệt, thực hiện
            </Button>
            <Input
              value={hint}
              onChange={(e) => setHint(e.target.value)}
              placeholder="Lý do không duyệt (tuỳ chọn)"
              aria-label="Lý do không duyệt"
              className="h-8 min-w-40 flex-1 text-sm"
            />
            <Button size="sm" variant="outline" onClick={() => onDecide(false, hint)} disabled={busy}>
              <X data-icon="inline-start" />
              Không duyệt
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">Hoặc tự viết câu bên dưới: thao tác sẽ bị bỏ.</p>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="flex items-center gap-1.5 text-sm font-medium">
            <Sparkles className="size-4" aria-hidden />
            {draft ? "Gợi ý của agent" : "Agent chưa soạn được, bạn tự viết hoặc soạn lại"}
          </span>
          {pending.docs.slice(0, 3).map((d) => (
            <Badge key={d} variant="outline" className="font-mono text-[11px]">
              {d}
            </Badge>
          ))}
          <div className="ml-auto flex flex-wrap gap-1">
            {(draft ? HINTS : ["Soạn lại"]).map((h) => (
              <Button key={h} size="xs" variant="ghost" disabled={busy} onClick={() => onRewrite(h)}>
                <RefreshCw data-icon="inline-start" />
                {h}
              </Button>
            ))}
          </div>
        </div>
      )}

      <div className="flex items-end gap-2">
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={3}
          className="max-h-48 min-h-20 resize-none"
          placeholder="Câu bạn gửi cho khách…"
          aria-label="Câu gửi cho khách"
          disabled={busy}
        />
        <div className="flex flex-col gap-1.5">
          <Button onClick={() => onSend(line, false)} disabled={busy || !line || !ready || wrong}>
            {busy ? <Spinner data-icon="inline-start" /> : <Send data-icon="inline-start" />}
            Gửi
          </Button>
          {wrong ? (
            <Button variant="destructive" size="sm" onClick={() => onSend(line, true)} disabled={busy}>
              Vẫn gửi
            </Button>
          ) : null}
        </div>
      </div>
      {findings.length ? <FindingList findings={findings} /> : null}
      <p className="text-xs text-muted-foreground" aria-live="polite">
        {!line ? "Viết câu trả lời cho khách." : !ready ? "Đang kiểm chính sách…" : wrong ? "Câu có lỗi, sửa lại hoặc bấm Vẫn gửi." : "Đã kiểm, gửi được."}
      </p>
    </div>
  )
}
