"use client"

import * as React from "react"
import { RefreshCw, Search } from "lucide-react"

import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { initials } from "@/components/user-menu"
import { CHANNEL_LABEL, OUTCOME_LABEL, STATUS_LABEL, identityLabel, relativeTime, who } from "@/lib/format"
import type { CallSummary } from "@/lib/types"
import { cn } from "@/lib/utils"

type Status = "all" | "open" | "ended"

function CallRow({ call, selected, onSelect }: { call: CallSummary; selected: boolean; onSelect: () => void }) {
  const name = who(call.customer)
  return (
    <button
      type="button"
      onClick={onSelect}
      className={cn(
        "flex w-full gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition-colors hover:bg-muted",
        selected && "bg-primary/10",
      )}
    >
      <Avatar className="mt-0.5 size-9">
        <AvatarFallback>{call.customer?.name ? initials(call.customer.name) : "?"}</AvatarFallback>
      </Avatar>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex items-center justify-between gap-2">
          <span className={cn("truncate font-medium", selected && "text-primary")}>{name}</span>
          <span className="shrink-0 text-xs text-muted-foreground">{relativeTime(call.updated_at)}</span>
        </div>
        <p className="truncate text-xs text-muted-foreground">{call.last_text ?? identityLabel(call.identity)}</p>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge variant="outline">{CHANNEL_LABEL[call.channel] ?? call.channel}</Badge>
          <Badge variant={call.ended ? "secondary" : "default"}>{call.ended ? (call.outcome ? (OUTCOME_LABEL[call.outcome] ?? call.outcome) : STATUS_LABEL.ended) : STATUS_LABEL.open}</Badge>
        </div>
        <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
          <span className="truncate">{call.assignee ?? "Chưa phân công"}</span>
          <span className="shrink-0">{call.n_turns} lượt</span>
        </div>
      </div>
    </button>
  )
}

// Left column of the inbox: search, status / channel filters, one row per call opened on this gateway.
export function CallList({
  calls,
  selectedId,
  onSelect,
  onRefresh,
  action,
}: {
  calls: CallSummary[] | null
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
      <div className="flex flex-col gap-2 border-b p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold">Danh sách hội thoại</h2>
            <p className="text-xs text-muted-foreground">Kênh, người phụ trách, trạng thái trước khi mở.</p>
          </div>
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
        <div className="grid min-w-0 grid-cols-2 gap-2">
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
        <div className="flex flex-col gap-0.5 p-2">
          {calls === null ? (
            <>
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </>
          ) : shown.length === 0 ? (
            <p className="p-3 text-sm text-muted-foreground">{calls.length ? "Không có cuộc nào khớp bộ lọc." : "Chưa có cuộc nào. Bấm “Cuộc mới”."}</p>
          ) : (
            shown.map((c) => <CallRow key={c.session_id} call={c} selected={c.session_id === selectedId} onSelect={() => onSelect(c.session_id)} />)
          )}
        </div>
      </ScrollArea>
    </aside>
  )
}
