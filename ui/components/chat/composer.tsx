"use client"

import * as React from "react"
import { ArrowUp, Send } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { cn } from "@/lib/utils"

// The customer's line (M1: the operator types what the customer says; the agent answers by itself).
// Enter sends, Shift+Enter breaks the line. Disabled while a turn streams or after the call is closed.
export function Composer({ onSend, disabled, busy, copilot, tools }: { onSend: (text: string) => void; disabled?: boolean; busy?: boolean; copilot?: boolean; tools?: React.ReactNode }) {
  const [text, setText] = React.useState("")

  function submit() {
    const line = text.trim()
    if (!line || disabled || busy) return
    setText("")
    onSend(line)
  }

  const hint = copilot ? "agent soạn gợi ý, bạn duyệt rồi mới gửi" : "agent tự trả lời"
  const send = (
    <Button type="submit" size={tools ? "icon-lg" : "icon"} data-role={tools ? "send" : undefined} disabled={disabled || busy || !text.trim()} aria-label="Gửi">
      {busy ? <Spinner /> : tools ? <ArrowUp /> : <Send />}
    </Button>
  )

  return (
    <form
      className={cn("flex flex-col gap-2 p-3", tools && "p-4")}
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <div className={cn("flex gap-2", tools ? "flex-col" : "items-end")}>
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault()
              submit()
            }
          }}
          placeholder={disabled ? "Cuộc gọi đã xử lý xong" : "Khách nói gì…"}
          disabled={disabled}
          rows={2}
          data-slot="composer-input"
          className={cn("max-h-40 resize-none", tools ? "min-h-11" : "min-h-16")}
          aria-label="Lời khách"
        />
        {tools ? (
          <div className="flex items-center gap-2">
            {tools}
            <p className="min-w-0 flex-1 truncate text-xs text-muted-foreground"><span className="md:max-lg:hidden">{hint}</span></p>
            {send}
          </div>
        ) : (
          send
        )}
      </div>
      {tools ? null : <p className="text-xs text-muted-foreground">Enter gửi · Shift + Enter xuống dòng · {hint}</p>}
    </form>
  )
}
