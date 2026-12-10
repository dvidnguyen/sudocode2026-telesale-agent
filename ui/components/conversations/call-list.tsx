"use client"

import * as React from "react"
import { BookOpen, Globe, MessageCircle, MessagesSquare, Phone, RefreshCw, Search, type LucideIcon } from "lucide-react"

import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { GlidePane } from "@/components/glass/glide-pane"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { initials } from "@/components/user-menu"
import { CHANNEL_LABEL, OUTCOME_LABEL, STATUS_LABEL, identityLabel, relativeTime, who } from "@/lib/format"
import type { CallSummary } from "@/lib/types"

type Status = "all" | "open" | "ended"

const CHANNEL_ICON: Record<string, LucideIcon> = { hotline: Phone, chat_fanpage: MessagesSquare, zalo_oa: MessageCircle, web_chat: Globe }

function CallRow({ call, hasKnowledgeGap, selected, onSelect }: {
  call: CallSummary
  hasKnowledgeGap: boolean
  selected: boolean
  onSelect: () => void
}) {
  const status = call.ended ? (call.outcome ? (OUTCOME_LABEL[call.outcome] ?? call.outcome) : STATUS_LABEL.ended) : STATUS_LABEL.open
  const ChannelIcon = CHANNEL_ICON[call.channel] ?? Phone
  return (
    <button
      type="button"
      onClick={onSelect}
      data-slot="call-row"
      data-selected={selected || undefined}
      data-knowledge-gap={hasKnowledgeGap || undefined}
      className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left text-sm transition-colors"
    >
      <Avatar className="size-10">
        <AvatarFallback>{call.customer?.name ? initials(call.customer.name) : "?"}</AvatarFallback>
      </Avatar>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex items-baseline gap-1.5">
          <span className="truncate font-semibold">{who(call.customer)}</span>
          <span className="shrink-0 text-xs text-muted-foreground md:max-lg:hidden">{relativeTime(call.updated_at)}</span>
        </div>
        <p className="truncate text-muted-foreground">{call.last_text ?? identityLabel(call.identity)}</p>
        {hasKnowledgeGap ? (
          <Badge variant="outline" className="h-5 gap-1 border-destructive/25 bg-destructive/5 px-1.5 text-[11px] font-medium text-destructive">
            <BookOpen aria-hidden="true" />
            Đã gửi C.5
          </Badge>
        ) : null}
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1 text-xs">
        <span data-slot="channel-chip" className="flex h-6 items-center gap-1 rounded-full border px-2 md:max-lg:hidden">
          <ChannelIcon aria-hidden className="size-3" />
          {CHANNEL_LABEL[call.channel] ?? call.channel}
        </span>
        <span data-slot="call-status" data-open={!call.ended || undefined} className="text-muted-foreground">
          {status}
        </span>
      </div>
    </button>
  )
}

// Left column of the inbox: search, status / channel filters, one row per call opened on this gateway.
export function CallList({
  calls,
  knowledgeSessions,
  selectedId,
  onSelect,
  onRefresh,
  action,
}: {
  calls: CallSummary[] | null
  knowledgeSessions: ReadonlySet<string>
  selectedId: string | null
  onSelect: (sessionId: string) => void
  onRefresh: () => void
  action: React.ReactNode
}) {
  const [query, setQuery] = React.useState("")
  const [status, setStatus] = React.useState<Status>("all")
  const [channel, setChannel] = React.useState<string>("all")
  const channels = React.useMemo(() => [...new Set((calls ?? []).map((c) => c.channel))], [calls])
  const statusItems: Record<Status, string> = { all: "Mọi trạng thái", open: STATUS_LABEL.open, ended: STATUS_LABEL.ended }
  const channelItems = Object.fromEntries([["all", "Mọi kênh"], ...channels.map((ch) => [ch, CHANNEL_LABEL[ch] ?? ch])]) as Record<string, string>
  const q = query.trim().toLowerCase()
  const shown = (calls ?? []).filter(
    (c) =>
      (status === "all" || (status === "ended") === c.ended) &&
      (channel === "all" || c.channel === channel) &&
      (!q || who(c.customer).toLowerCase().includes(q) || identityLabel(c.identity).toLowerCase().includes(q) || (c.last_text ?? "").toLowerCase().includes(q)),
  )

  return (
    <aside className="flex min-h-0 flex-col border-r">
      <div className="flex flex-col gap-3 p-4 pb-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-2xl font-semibold tracking-tight whitespace-nowrap md:max-lg:text-base">Hội thoại</h2>
          <div className="flex shrink-0 items-center gap-1">
            <Button variant="ghost" size="icon-sm" onClick={onRefresh} aria-label="Tải lại">
              <RefreshCw />
            </Button>
            {action}
          </div>
        </div>
        <InputGroup>
          <InputGroupAddon>
            <Search />
          </InputGroupAddon>
          <InputGroupInput type="text" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Tìm hội thoại, khách hàng…" aria-label="Tìm hội thoại" />
        </InputGroup>
        <div className="grid min-w-0 grid-cols-[1.2fr_1fr] gap-2 md:max-lg:grid-cols-1">
          <Select items={statusItems} value={status} onValueChange={(v) => setStatus((v as Status) ?? "all")}>
            <SelectTrigger size="sm" className="w-full min-w-0" aria-label="Lọc trạng thái">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {(Object.keys(statusItems) as Status[]).map((k) => (
                  <SelectItem key={k} value={k}>
                    {statusItems[k]}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
          <Select items={channelItems} value={channel} onValueChange={(v) => setChannel(v ?? "all")}>
            <SelectTrigger size="sm" className="w-full min-w-0" aria-label="Lọc kênh">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {Object.keys(channelItems).map((ch) => (
                  <SelectItem key={ch} value={ch}>
                    {channelItems[ch]}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      </div>
      <ScrollArea className="min-h-0 flex-1">
        <div className="relative isolate flex flex-col gap-0.5 px-2 pb-3">
          <GlidePane selector='[data-slot="call-row"][data-selected]' />
          {calls === null ? (
            <>
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </>
          ) : shown.length === 0 ? (
            <p className="p-3 text-sm text-muted-foreground">{calls.length ? "Không có cuộc nào khớp bộ lọc." : "Chưa có cuộc nào. Bấm “Cuộc mới”."}</p>
          ) : (
            shown.map((c) => (
              <CallRow key={c.session_id} call={c} hasKnowledgeGap={knowledgeSessions.has(c.session_id)}
                selected={c.session_id === selectedId} onSelect={() => onSelect(c.session_id)} />
            ))
          )}
        </div>
      </ScrollArea>
    </aside>
  )
}
