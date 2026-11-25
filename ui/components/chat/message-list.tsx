"use client"

import * as React from "react"
import Link from "next/link"
import { Bot, Check, Headset, ThumbsDown, ThumbsUp, User } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { ScrollArea } from "@/components/ui/scroll-area"
import { timeOfDay } from "@/lib/format"
import type { TurnFeedback } from "@/lib/types"
import { cn } from "@/lib/utils"

export type ChatMessage = {
  id: string
  role: "customer" | "agent" | "staff"
  text: string
  at?: string
  pending?: boolean
  turn?: number
  note?: string // copilot: how the suggestion was used
  feedback?: TurnFeedback | null
}

const SENDER: Record<ChatMessage["role"], string> = { customer: "Khách", agent: "Agent AI", staff: "Nhân sự" }

// Messages fade out under the floating bars, so the glass stays clear instead of taking the bubbles' blue.
function edgeFade(top: number, bottom: number) {
  return `linear-gradient(to bottom, rgb(0 0 0 / 0.12) ${Math.max(0, top - 22)}px, #000 ${top + 18}px, #000 calc(100% - ${bottom + 18}px), rgb(0 0 0 / 0.12) calc(100% - ${Math.max(0, bottom - 22)}px))`
}

// Bubbles for one call, inbox convention: the customer (the other party) on the left, our side on the right.
// A small sender line above each bubble says who wrote it (the customer, the AI agent, or a staff member) and
// when; completed agent turns also offer 👍 / 👎 staff feedback controls for C.5.
export function MessageList({
  messages,
  customerName,
  onFeedback,
  feedbackDisabled,
  inset,
  className,
}: {
  messages: ChatMessage[]
  customerName?: string
  onFeedback?: (turn: number, vote: "up" | "down", messageText: string, feedback?: TurnFeedback | null) => void
  feedbackDisabled?: boolean
  inset?: { top: number; bottom: number } // heights of the bars floating over the list
  className?: string
}) {
  const endRef = React.useRef<HTMLDivElement>(null)
  React.useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" })
  }, [messages, inset?.bottom])

  return (
    <ScrollArea className={cn("min-h-0 flex-1", className)} style={inset ? { maskImage: edgeFade(inset.top, inset.bottom) } : undefined}>
      <div className={cn("flex flex-col gap-4 p-4", inset && "mx-auto w-full max-w-3xl gap-5")} style={inset ? { paddingTop: inset.top + 16, paddingBottom: inset.bottom + 16 } : undefined}>
        {messages.map((m) => {
          const ours = m.role !== "customer"
          const sender = m.role === "customer" && customerName ? customerName : SENDER[m.role]
          return (
            <div key={m.id} className={cn("group/msg flex flex-col gap-1", ours ? "items-end" : "items-start")}>
              <div className={cn("flex items-center gap-1.5 text-xs text-muted-foreground", inset ? "px-2" : "px-9", ours && "flex-row-reverse")}>
                <span className="font-medium text-foreground/80">{sender}</span>
                {m.pending ? <span>· đang trả lời</span> : m.at ? <span>· {timeOfDay(m.at)}</span> : null}
                {m.note ? <span>· {m.note}</span> : null}
                {ours && !m.pending ? <Check className="size-3" aria-label="đã gửi" /> : null}
              </div>
              <div className={cn("flex w-full items-end gap-2", ours ? "flex-row-reverse" : "flex-row")}>
                <div
                  className={cn(
                    "flex size-7 shrink-0 items-center justify-center rounded-full",
                    ours ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground", inset && "hidden",
                  )}
                  aria-hidden
                >
                  {m.role === "customer" ? <User className="size-4" /> : m.role === "staff" ? <Headset className="size-4" /> : <Bot className="size-4" />}
                </div>
                <div
                  className={cn(
                    "max-w-[78%] text-sm leading-relaxed whitespace-pre-wrap",
                    inset ? "rounded-[20px] px-4 py-2.5" : "rounded-2xl px-3.5 py-2",
                    ours ? "rounded-br-sm bg-primary text-primary-foreground" : "rounded-bl-sm bg-muted text-foreground",
                  )}
                >
                  {m.text}
                  {m.pending ? <span className="ml-0.5 inline-block w-2 animate-pulse" aria-label="đang trả lời">▍</span> : null}
                </div>
              </div>
              {ours && !m.pending && m.turn && onFeedback ? (
                <div className={cn("flex items-center gap-1", inset ? "px-1" : "px-9 pt-0.5", inset && !m.feedback && "opacity-0 transition-opacity group-focus-within/msg:opacity-100 group-hover/msg:opacity-100 [@media(hover:none)]:opacity-100")}>
                  <button
                    type="button"
                    disabled={feedbackDisabled}
                    onClick={() => onFeedback(m.turn!, "up", m.text, m.feedback)}
                    aria-label={`Đánh giá tốt lượt ${m.turn}`}
                    className={cn(
                      "inline-flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50",
                      m.feedback?.vote === "up" && "bg-success/15 text-success hover:bg-success/20 hover:text-success",
                    )}
                  >
                    <ThumbsUp className="size-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={feedbackDisabled}
                    onClick={() => onFeedback(m.turn!, "down", m.text, m.feedback)}
                    aria-label={`Đánh giá chưa tốt lượt ${m.turn}`}
                    className={cn(
                      "inline-flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50",
                      m.feedback?.vote === "down" && "bg-destructive/15 text-destructive hover:bg-destructive/20 hover:text-destructive",
                    )}
                  >
                    <ThumbsDown className="size-3.5" />
                  </button>
                  {m.feedback?.proposed_case_id ? (
                    <Link href="/knowledge-gaps" className="ml-1">
                      <Badge variant="outline" className="h-5 text-[11px] hover:bg-muted">
                        C.5 candidate
                      </Badge>
                    </Link>
                  ) : null}
                </div>
              ) : null}
            </div>
          )
        })}
        <div ref={endRef} style={inset ? { scrollMarginBottom: inset.bottom + 16 } : undefined} />
      </div>
    </ScrollArea>
  )
}
