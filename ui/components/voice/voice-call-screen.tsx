"use client"

import * as React from "react"
import { Headset, Mic, MicOff, MessageSquareText, PhoneCall, PhoneOff } from "lucide-react"

import { MessageList } from "@/components/chat/message-list"
import { Composer } from "@/components/chat/composer"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { LevelBar } from "@/components/voice/level-bar"
import { STATUS, useVoiceCall } from "@/components/voice/use-voice-call"
import { endCall, startCall } from "@/lib/api"
import type { CustomerPublic, EndCallResult } from "@/lib/types"
import { cn } from "@/lib/utils"

type Phase = "setup" | "connecting" | "live" | "ended"
type Mode = "voice" | "chat"

const DEFAULT_ON = "2026-10-15" // BTC reference_date, like the CLI --on
// Customer-facing call page: call the hotline by voice (mic ↔ agent audio) or text, on the same CallAgent.
// Turn-taking is half-duplex by default (docs/architecture/voice/voicestream/README.md): the mic is closed while the agent speaks; speaking
// while the agent is still working is sent as an interjection and answered right after. With "Cho ngắt lời" (headset)
// the mic stays open: speaking over the agent stops its audio and the stored reply is cut to what was heard.
export function VoiceCallScreen() {
  const [phase, setPhase] = React.useState<Phase>("setup")
  const [mode, setMode] = React.useState<Mode>("voice")
  const [phone, setPhone] = React.useState("")
  const [on, setOn] = React.useState(DEFAULT_ON)
  const [customer, setCustomer] = React.useState<CustomerPublic | null>(null)
  const [result, setResult] = React.useState<EndCallResult | null>(null)
  const session = React.useRef<string | null>(null)
  const call = useVoiceCall()
  const { messages, status, note, error, setError, micOn, bargeOn, busy, measures } = call

  async function start(next: Mode) {
    if (!phone.trim()) return
    setMode(next)
    setError(null)
    setPhase("connecting")
    try {
      if (next === "voice") await call.prepare() // inside the click: autoplay is allowed
      const res = await startCall({ phone: phone.trim() }, on)
      session.current = res.session_id
      setCustomer(res.customer)
      if (next === "voice") {
        await call.connect(res.session_id, () => setPhase("live"))
      } else {
        call.openText(res.session_id)
        call.setNote(null)
        setPhase("live")
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      call.hangUp()
      setPhase("setup")
    }
  }

  function hangUp() {
    call.hangUp()
    const sid = session.current
    if (sid) {
      setPhase("ended")
      endCall(sid).then(setResult).catch((e) => setError(e instanceof Error ? e.message : String(e)))
    }
  }

  const who = customer?.status === "known" ? `${customer.honorific ?? ""} ${customer.name ?? ""}`.trim() : "Khách mới"

  if (phase === "setup" || phase === "connecting") {
    return (
      <main className="flex min-h-svh items-center justify-center bg-sidebar p-4">
        <div className="flex w-full max-w-sm flex-col gap-6 pane p-6">
          <div className="flex items-center gap-2 font-semibold">
            <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Headset className="size-4" />
            </span>
            Gọi tổng đài
          </div>
          <form
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault()
              void start("voice")
            }}
          >
            <label className="flex flex-col gap-1.5 text-sm">
              Số điện thoại của bạn
              <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="0984726714" inputMode="tel" autoFocus />
            </label>
            <label className="flex flex-col gap-1.5 text-sm">
              Ngày gọi (mô phỏng)
              <Input type="date" value={on} onChange={(e) => setOn(e.target.value)} />
            </label>
            <div className="flex gap-2">
              <Button type="submit" className="flex-1" disabled={!phone.trim() || phase === "connecting"}>
                {phase === "connecting" && mode === "voice" ? <Spinner /> : <PhoneCall data-icon="inline-start" />}
                Gọi
              </Button>
              <Button type="button" variant="outline" className="flex-1" disabled={!phone.trim() || phase === "connecting"} onClick={() => void start("chat")}>
                <MessageSquareText data-icon="inline-start" />
                Nhắn tin
              </Button>
            </div>
          </form>
          {note ? <p className="text-sm text-muted-foreground">{note}</p> : null}
          {error ? <p className="text-sm text-destructive">{error}</p> : null}
          <p className="text-xs text-muted-foreground">Gọi bằng giọng nói cần quyền micro. Nên dùng tai nghe để agent không tự nghe lại tiếng của mình.</p>
        </div>
      </main>
    )
  }

  return (
    <main className="flex h-svh flex-col gap-3 p-3">
      <header className="pane flex items-center gap-3 px-4 py-3">
        <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
          <Headset className="size-4" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm font-semibold">{who}</span>
          <span className="text-xs text-muted-foreground">{mode === "voice" ? "Cuộc gọi thoại" : "Nhắn tin"} · ngày {on}</span>
        </div>
        {phase === "live" && mode === "voice" ? (
          <>
            <Badge variant={status === "listening" ? "secondary" : "default"} className="gap-1.5">
              <span className={cn("size-2 rounded-full bg-current", status !== "listening" && "animate-pulse")} />
              {STATUS[status]}
            </Badge>
            <LevelBar level={call.level} />
            <label className="flex items-center gap-1.5 text-xs text-muted-foreground" title="Cần tai nghe: loa ngoài có thể làm agent tự ngắt lời mình">
              <Switch checked={bargeOn} onCheckedChange={call.setBarge} aria-label="Cho ngắt lời" />
              Cho ngắt lời
            </label>
            <Button size="icon" variant={micOn ? "outline" : "secondary"} onClick={call.toggleMic} aria-label={micOn ? "Tắt micro" : "Bật micro"}>
              {micOn ? <Mic /> : <MicOff />}
            </Button>
          </>
        ) : null}
        {phase === "live" ? (
          <Button variant="destructive" size="sm" onClick={() => hangUp()}>
            <PhoneOff data-icon="inline-start" />
            Kết thúc
          </Button>
        ) : null}
      </header>
      {note || error ? (
        <div className="pane px-4 py-2 text-sm">
          {note ? <span className="text-muted-foreground">{note} </span> : null}
          {error ? <span className="text-destructive">{error}</span> : null}
        </div>
      ) : null}
      <div className="flex min-h-0 flex-1 gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <MessageList messages={messages} customerName={who} inset={{ top: 0, bottom: 0 }} />
          {phase === "live" ? (
            <div className="pane">
              <Composer onSend={(t) => void call.sendText(t)} busy={busy} />
            </div>
          ) : (
            <div className="pane p-4 text-sm">
              {result ? (
                <span>
                  Đã kết thúc cuộc gọi · kết quả <b>{result.outcome ?? "—"}</b> · ghi {result.writes.length} mục vào bộ nhớ
                </span>
              ) : (
                <span className="flex items-center gap-2 text-muted-foreground">
                  <Spinner /> Đang ghi bộ nhớ cuộc gọi…
                </span>
              )}
            </div>
          )}
        </div>
        {mode === "voice" ? (
          <aside className="hidden w-64 shrink-0 pane flex-col gap-2 p-4 text-xs md:flex">
            <span className="font-medium">Số đo mỗi lượt (ms)</span>
            <table className="w-full tabular-nums">
              <thead className="text-muted-foreground">
                <tr>
                  <th className="text-left font-normal">#</th>
                  <th className="text-right font-normal">ASR</th>
                  <th className="text-right font-normal">TTFA</th>
                  <th className="text-right font-normal">nội dung</th>
                </tr>
              </thead>
              <tbody>
                {measures.map((m) => (
                  <tr key={m.n}>
                    <td>{m.n}</td>
                    <td className="text-right">{m.asr ?? "—"}</td>
                    <td className="text-right">{m.ttfa ?? "—"}</td>
                    <td className="text-right">{m.ttfaContent ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-muted-foreground">
              TTFA = từ lúc khách ngừng nói đến audio đầu tiên (gồm cả câu chờ); &quot;nội dung&quot; = câu trả lời thật. Đo phía server cộng độ trễ cắt câu của trình duyệt.
            </p>
          </aside>
        ) : null}
      </div>
    </main>
  )
}
