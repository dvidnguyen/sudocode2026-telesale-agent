"use client"

import * as React from "react"
import { ArrowUp, Mic, Send, X } from "lucide-react"

import { useDictation, Waveform } from "@/components/chat/voice-input"

import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { cn } from "@/lib/utils"

// The customer's line (M1: the operator types what the customer says; the agent answers by itself).
// Enter sends, Shift+Enter breaks the line. Disabled while a turn streams or after the call is closed.
// `voice` adds a mic toggle: speech shows live in the box (partial in grey), to be checked before sending.
export function Composer({ onSend, disabled, busy, copilot, tools, voice }: { onSend: (text: string) => void; disabled?: boolean; busy?: boolean; copilot?: boolean; tools?: React.ReactNode; voice?: boolean }) {
  const [text, setText] = React.useState("")

  const withHeard = (t: string, heard: string) => (heard && t.trim() ? `${t.trimEnd()} ${heard}` : heard || t)
  const dictation = useDictation((heard) => setText((t) => withHeard(t, heard)))
  const listening = dictation.state !== "idle"
  const cancelDictation = dictation.cancel

  React.useEffect(() => {
    if (disabled) cancelDictation() // the call closed while recording
  }, [disabled, cancelDictation])

  function submit() {
    const line = text.trim()
    if (!line || disabled || busy || listening) return
    setText("")
    onSend(line)
  }

  const hint = copilot ? "agent soạn gợi ý, bạn duyệt rồi mới gửi" : "agent tự trả lời"
  const send = (
    <Button type="submit" size={tools ? "icon-lg" : "icon"} data-role={tools ? "send" : undefined} disabled={disabled || busy || listening || !text.trim()} aria-label="Gửi">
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
        {listening ? (
          // Stands in for the textarea: only here can the partial be styled apart from the settled text.
          <div role="status" className="flex max-h-40 min-h-16 min-w-0 flex-1 flex-col-reverse overflow-y-auto px-1.5 py-1 text-[0.9375rem]">
            <p className="my-auto whitespace-pre-wrap">
              {withHeard(text, dictation.heard)}{" "}
              <span className="text-muted-foreground italic">
                {dictation.partial || (dictation.state === "finishing" ? "đang chép nốt…" : dictation.loading ? "đang nạp model, cứ nói…" : dictation.heard ? "" : "Đang nghe…")}
              </span>
            </p>
          </div>
        ) : <Textarea
          autoFocus={voice}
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
        />}
        {voice ? (
          <Button
            type="button"
            variant={listening ? "secondary" : "ghost"}
            size="icon"
            className={cn(listening && "text-(--link)")}
            onClick={() => void (listening ? dictation.stop() : dictation.start())}
            disabled={disabled || dictation.state === "finishing"}
            aria-pressed={listening}
            aria-label={listening ? "Dừng nói" : "Nói"}
            title={listening ? "Dừng nói" : "Nói"}
          >
            <Mic />
          </Button>
        ) : null}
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
      {dictation.error ? <p role="alert" className="text-xs text-destructive">{dictation.error}</p> : null}
      {listening ? (
        <div className="flex h-5 items-center justify-end gap-2">
          <Button type="button" variant="ghost" size="icon-xs" onClick={dictation.cancel} aria-label="Huỷ ghi âm" title="Huỷ">
            <X />
          </Button>
          <Waveform level={dictation.level} />
        </div>
      ) : tools ? null : <p className="flex h-5 items-center text-xs text-muted-foreground">Enter gửi · Shift + Enter xuống dòng · {hint}</p>}
    </form>
  )
}
