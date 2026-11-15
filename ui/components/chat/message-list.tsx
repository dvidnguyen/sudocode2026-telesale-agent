"use client"

import * as React from "react"
import { Bot, Check, User } from "lucide-react"

import { ScrollArea } from "@/components/ui/scroll-area"
import { timeOfDay } from "@/lib/format"
import { cn } from "@/lib/utils"

export type ChatMessage = { id: string; role: "customer" | "agent" | "staff"; text: string; at?: string; pending?: boolean }

const SENDER: Record<ChatMessage["role"], string> = { customer: "Khách", agent: "Agent AI", staff: "Nhân sự" }

// Bubbles for one call, inbox convention: the customer (the other party) on the left, our side on the right.
// A small sender line above each bubble says who wrote it (the customer, the AI agent, or a staff member) and
// when; the last agent bubble grows sentence by sentence while the gateway streams.
export function MessageList({ messages, customerName, className }: { messages: ChatMessage[]; customerName?: string; className?: string }) {
  const endRef = React.useRef<HTMLDivElement>(null)
  React.useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" })
  }, [messages])

  return (
    <ScrollArea className={cn("min-h-0 flex-1", className)}>
      <div className="flex flex-col gap-4 p-4">
        {messages.map((m) => {
          const ours = m.role !== "customer"
          const sender = m.role === "customer" && customerName ? customerName : SENDER[m.role]
          return (
            <div key={m.id} className={cn("flex flex-col gap-1", ours ? "items-end" : "items-start")}>
              <div className={cn("flex items-center gap-1.5 px-9 text-xs text-muted-foreground", ours && "flex-row-reverse")}>
                <span className="font-medium text-foreground/80">{sender}</span>
                {m.pending ? <span>· đang trả lời</span> : m.at ? <span>· {timeOfDay(m.at)}</span> : null}
                {ours && !m.pending ? <Check className="size-3" aria-label="đã gửi" /> : null}
              </div>
              <div className={cn("flex items-end gap-2", ours ? "flex-row-reverse" : "flex-row")}>
                <div
                  className={cn(
                    "flex size-7 shrink-0 items-center justify-center rounded-full",
                    ours ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground",
                  )}
                  aria-hidden
                >
                  {m.role === "customer" ? <User className="size-4" /> : <Bot className="size-4" />}
                </div>
                <div
                  className={cn(
                    "max-w-[78%] rounded-2xl px-3.5 py-2 text-sm leading-relaxed whitespace-pre-wrap",
                    ours ? "rounded-br-sm bg-primary text-primary-foreground" : "rounded-bl-sm bg-muted text-foreground",
                  )}
                >
                  {m.text}
                  {m.pending ? <span className="ml-0.5 inline-block w-2 animate-pulse" aria-label="đang trả lời">▍</span> : null}
                </div>
              </div>
            </div>
          )
        })}
        <div ref={endRef} />
      </div>
    </ScrollArea>
  )
}
