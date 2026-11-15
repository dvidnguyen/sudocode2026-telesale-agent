"use client"

import * as React from "react"
import { Send } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"

// The customer's line. Enter sends, Shift+Enter breaks the line. Disabled while a turn streams or after end_call.
export function Composer({ onSend, disabled, busy }: { onSend: (text: string) => void; disabled?: boolean; busy?: boolean }) {
  const [text, setText] = React.useState("")

  function submit() {
    const line = text.trim()
    if (!line || disabled || busy) return
    setText("")
    onSend(line)
  }

  return (
    <form
      className="flex items-end gap-2 border-t bg-background p-3"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <Textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault()
            submit()
          }
        }}
        placeholder={disabled ? "Cuộc gọi đã kết thúc" : "Khách nói gì…"}
        disabled={disabled}
        rows={1}
        className="max-h-40 min-h-9 resize-none"
        aria-label="Lời khách"
      />
      <Button type="submit" size="icon" disabled={disabled || busy || !text.trim()} aria-label="Gửi">
        {busy ? <Spinner /> : <Send />}
      </Button>
    </form>
  )
}
