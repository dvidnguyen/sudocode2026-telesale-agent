"use client"

import * as React from "react"
import { RefreshCw, Send, Sparkles, TriangleAlert, Undo2, WandSparkles } from "lucide-react"

import { ActionForm } from "@/components/copilot/action-form"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { ApiError, checkReply, reviseReply } from "@/lib/api"
import type { CopilotEdits, CopilotFinding, CopilotPending } from "@/lib/types"
import { cn } from "@/lib/utils"

// Tone of the sentence in the box (label → what the editor is asked).
const TONES = [
  { label: "Ngắn gọn", hint: "ngắn gọn hơn, bỏ chữ thừa" },
  { label: "Nhẹ nhàng", hint: "nhẹ nhàng, lễ phép hơn" },
  { label: "Đồng cảm", hint: "mở đầu bằng nửa câu đồng cảm với điều khách vừa nói" },
  { label: "Trang trọng", hint: "trang trọng, chuyên nghiệp hơn" },
]
// Another draft from the agent, with its tools and documents.
const REWRITES = [
  { label: "Soạn câu khác", hint: "viết câu khác, cách nói khác" },
  { label: "Nêu rõ giá, khuyến mãi", hint: "nêu rõ giá và khuyến mãi" },
]
const CHECK_DELAY_MS = 500

function FindingList({ findings }: { findings: CopilotFinding[] }) {
  return (
    <ul className="flex flex-col gap-1.5">
      {findings.map((f) => (
        <li key={f.kind} className={cn("flex gap-2 text-xs", f.severity === "error" ? "text-destructive" : "text-(--warning)")}>
          <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span>
            {f.message} <span className="text-muted-foreground">{f.suggestion}</span>
            {f.source ? (
              <Tooltip>
                <TooltipTrigger render={<span className="ml-1 cursor-help text-muted-foreground underline decoration-dotted" />}>{f.source.chunk_id}</TooltipTrigger>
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
  onDecide: (approve: boolean, reason: string, edits: CopilotEdits) => void
}) {
  const draft = pending.fallback ? "" : pending.text
  const [text, setText] = React.useState(draft)
  // `for` = the text these findings belong to: anything else has not been checked yet.
  const [checked, setChecked] = React.useState<{ for: string; findings: CopilotFinding[] } | null>(null)
  const [revising, setRevising] = React.useState<string | null>(null) // "fix" or the tone's label
  const [before, setBefore] = React.useState<string | null>(null) // the sentence before the last edit, for undo
  const [problem, setProblem] = React.useState<string | null>(null)
  const line = text.trim()
  const locked = busy || revising !== null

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

  function type(value: string) {
    setText(value)
    setBefore(null)
    setProblem(null)
  }

  async function revise(what: string, hint: string) {
    if (!line || locked) return
    setRevising(what)
    setProblem(null)
    try {
      const out = await reviseReply(sessionId, line, hint)
      setBefore(text)
      setText(out.text)
      setChecked({ for: out.text.trim(), findings: out.findings })
    } catch (e) {
      setProblem(e instanceof ApiError && e.code !== "gateway_down" ? e.message : "Không kết nối được gateway.")
    } finally {
      setRevising(null)
    }
  }

  const status = !line
    ? "Viết câu trả lời cho khách."
    : revising
      ? revising === "fix" ? "Đang sửa theo cảnh báo…" : `Đang đổi giọng: ${revising.toLowerCase()}…`
      : !ready
        ? "Đang kiểm chính sách…"
        : wrong
          ? "Câu có lỗi, chưa nên gửi."
          : findings.length
            ? "Gửi được, nên xem lại cảnh báo."
            : "Đã kiểm, gửi được."

  return (
    <div className="flex flex-col gap-3 p-4">
      {pending.kind === "action" ? (
        <ActionForm actions={pending.actions} busy={locked} onDecide={onDecide} />
      ) : (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="flex items-center gap-1.5 text-sm font-medium">
            <Sparkles className="size-4 text-(--link)" aria-hidden />
            {draft ? "Gợi ý của agent" : "Agent chưa soạn được, bạn tự viết hoặc soạn lại"}
          </span>
          {pending.docs.slice(0, 3).map((d) => (
            <Badge key={d} variant="outline" className="font-mono text-[11px]">
              {d}
            </Badge>
          ))}
          <div className="ml-auto flex flex-wrap gap-1">
            {(draft ? REWRITES : REWRITES.slice(0, 1)).map((r) => (
              <Button key={r.label} size="xs" variant="ghost" disabled={locked} onClick={() => onRewrite(r.hint)}>
                <RefreshCw data-icon="inline-start" />
                {r.label}
              </Button>
            ))}
          </div>
        </div>
      )}

      <Textarea
        value={text}
        onChange={(e) => type(e.target.value)}
        rows={2}
        className={cn("max-h-48 min-h-16 resize-none transition-opacity duration-300", revising && "opacity-60")}
        placeholder="Câu bạn gửi cho khách…"
        aria-label="Câu gửi cho khách"
        disabled={busy}
        readOnly={revising !== null}
      />

      {findings.length ? <FindingList findings={findings} /> : null}
      {problem ? <p className="text-xs text-destructive">{problem}</p> : null}

      <div className="flex flex-wrap items-center gap-1.5">
        {line
          ? TONES.map((t) => (
              <Button key={t.label} size="xs" variant="outline" disabled={locked} onClick={() => void revise(t.label, t.hint)}>
                {revising === t.label ? <Spinner data-icon="inline-start" /> : null}
                {t.label}
              </Button>
            ))
          : null}
        {before !== null ? (
          <Button
            size="xs"
            variant="ghost"
            disabled={locked}
            onClick={() => {
              setText(before)
              setBefore(null)
            }}
          >
            <Undo2 data-icon="inline-start" />
            Hoàn tác
          </Button>
        ) : null}
        <p className="min-w-24 flex-1 truncate text-xs text-muted-foreground" aria-live="polite">
          {status}
        </p>
        {findings.length ? (
          <Button size="sm" variant="outline" disabled={locked} onClick={() => void revise("fix", "")}>
            {revising === "fix" ? <Spinner data-icon="inline-start" /> : <WandSparkles data-icon="inline-start" />}
            Sửa giúp
          </Button>
        ) : null}
        {wrong ? (
          <Button variant="destructive" size="sm" className="rounded-full" onClick={() => onSend(line, true)} disabled={locked}>
            Vẫn gửi
          </Button>
        ) : null}
        <Button onClick={() => onSend(line, false)} disabled={locked || !line || !ready || wrong}>
          {busy ? <Spinner data-icon="inline-start" /> : <Send data-icon="inline-start" />}
          Gửi
        </Button>
      </div>
    </div>
  )
}
