"use client"

import * as React from "react"
import { Bot, User } from "lucide-react"

import { ScrollArea } from "@/components/ui/scroll-area"
import { cn } from "@/lib/utils"

export type ChatMessage = { id: string; role: "customer" | "agent"; text: string; pending?: boolean }

// Bubbles for one call, inbox convention: the customer (the other party) on the left, our agent on the right.
// The last agent bubble grows sentence by sentence while the gateway streams.
export function MessageList({ messages, className }: { messages: ChatMessage[]; className?: string }) {
  const endRef = React.useRef<HTMLDivElement>(null)
  React.useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" })
  }, [messages])

  return (
    <ScrollArea className={cn("min-h-0 flex-1", className)}>
      <div className="flex flex-col gap-3 p-4">
        {messages.map((m) => (
          <div key={m.id} className={cn("flex items-end gap-2", m.role === "agent" ? "flex-row-reverse" : "flex-row")}>
            <div
              className={cn(
                "flex size-7 shrink-0 items-center justify-center rounded-full",
                m.role === "agent" ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground",
              )}
              aria-hidden
            >
              {m.role === "customer" ? <User className="size-4" /> : <Bot className="size-4" />}
            </div>
            <div
              className={cn(
                "max-w-[78%] rounded-2xl px-3.5 py-2 text-sm leading-relaxed whitespace-pre-wrap",
                m.role === "agent" ? "rounded-br-sm bg-primary text-primary-foreground" : "rounded-bl-sm bg-muted text-foreground",
              )}
            >
              {m.text}
              {m.pending ? <span className="ml-0.5 inline-block w-2 animate-pulse" aria-label="đang trả lời">▍</span> : null}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>
    </ScrollArea>
  )
}
