"use client"

import { Mic, MicOff } from "lucide-react"

import { MessageList } from "@/components/chat/message-list"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import { STATUS, type useVoiceCall } from "@/components/voice/use-voice-call"
import { VoiceOrb } from "@/components/voice/voice-orb"

// Voice mode of the test console: the orb on top, what both sides said below it, mic controls at the bottom.
export function VoiceStage({ call, live, ended, customerName }: { call: ReturnType<typeof useVoiceCall>; live: boolean; ended: boolean; customerName?: string }) {
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-col items-center gap-1 pt-2">
        <VoiceOrb status={call.status} level={call.level} active={live && !ended} />
        <p role="status" className="text-sm font-medium">
          {ended ? "Đã kết thúc cuộc gọi" : live ? STATUS[call.status] : "Đang kết nối…"}
        </p>
        {call.note ? <p className="px-4 text-center text-xs text-muted-foreground">{call.note}</p> : null}
        {call.error ? <p className="px-4 text-center text-xs text-destructive">{call.error}</p> : null}
      </div>
      <MessageList messages={call.messages} customerName={customerName} />
      {ended ? null : (
        <div className="flex shrink-0 items-center justify-center gap-4 p-3">
          <Button variant={call.micOn ? "outline" : "secondary"} size="sm" onClick={call.toggleMic} disabled={!live}>
            {call.micOn ? <Mic data-icon="inline-start" /> : <MicOff data-icon="inline-start" />}
            {call.micOn ? "Micro đang bật" : "Micro đang tắt"}
          </Button>
          <label className="flex items-center gap-1.5 text-xs text-muted-foreground" title="Cần tai nghe: loa ngoài có thể làm agent tự ngắt lời mình">
            <Switch checked={call.bargeOn} onCheckedChange={call.setBarge} aria-label="Cho ngắt lời" />
            Cho ngắt lời
          </label>
        </div>
      )}
    </div>
  )
}
