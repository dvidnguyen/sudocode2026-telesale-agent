"use client"

import * as React from "react"
import { Send } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Kbd } from "@/components/ui/kbd"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"

// The customer's line (M1: the operator types what the customer says; the agent answers by itself).
// Enter sends, Shift+Enter breaks the line. Disabled while a turn streams or after the call is closed.
export function Composer({ onSend, disabled, busy, copilot }: { onSend: (text: string) => void; disabled?: boolean; busy?: boolean; copilot?: boolean }) {
  const [text, setText] = React.useState("")

  function submit() {
    const line = text.trim()
    if (!line || disabled || busy) return
    setText("")
    onSend(line)
  }

  return (
    <form
      className="flex flex-col gap-2 border-t bg-background p-3"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <div className="flex items-end gap-2">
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
          className="max-h-40 min-h-16 resize-none"
          aria-label="Lời khách"
        />
        <Button type="submit" size="icon" disabled={disabled || busy || !text.trim()} aria-label="Gửi">
          {busy ? <Spinner /> : <Send />}
        </Button>
      </div>
      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Kbd>Enter</Kbd> gửi · <Kbd>Shift</Kbd> + <Kbd>Enter</Kbd> xuống dòng · {copilot ? "agent soạn gợi ý, bạn duyệt rồi mới gửi" : "agent tự trả lời"}
      </p>
    </form>
  )
}
