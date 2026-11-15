"use client"

import { CallBriefPanel } from "@/components/brief/call-brief-panel"
import { MemoryTimeline } from "@/components/timeline/memory-timeline"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { initials } from "@/components/user-menu"
import { CHANNEL_LABEL, STATUS_LABEL, identityLabel, timeOfDay, who } from "@/lib/format"
import type { CallBrief, CustomerPublic, Identity, Timeline } from "@/lib/types"

// Right column. Three dense lines about the customer and the call (gateway facts), then the part a seller reads
// during the call, the Call Brief, with its own scroll; the memory timeline sits behind a tab.
export function CallPanel({
  identity,
  customer,
  channel,
  on,
  startedAt,
  assignee,
  ended,
  nTurns,
  brief,
  timeline,
  customerId,
}: {
  identity: Identity
  customer: CustomerPublic | null
  channel: string
  on: string
  startedAt: string
  assignee: string | null
  ended: boolean
  nTurns: number
  brief: CallBrief
  timeline: Timeline | null
  customerId?: string
}) {
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-col gap-1.5 border-b p-3">
        <div className="flex items-center gap-2.5">
          <Avatar className="size-9">
            <AvatarFallback>{customer?.name ? initials(customer.name) : "?"}</AvatarFallback>
          </Avatar>
          <span className="min-w-0 flex-1 truncate font-semibold">{who(customer)}</span>
          <Badge variant={ended ? "secondary" : "default"}>{ended ? STATUS_LABEL.ended : STATUS_LABEL.open}</Badge>
        </div>
        <p className="truncate text-xs text-muted-foreground">
          {identityLabel(identity)}
          {customer?.customer_id ? <> · <span className="font-mono">{customer.customer_id}</span></> : <> · chưa có trong CRM</>}
          {" · "}
          {CHANNEL_LABEL[channel] ?? channel}
        </p>
        <p className="truncate text-xs text-muted-foreground">
          {assignee ?? "Chưa phân công"} · {timeOfDay(startedAt)} · ngày gọi {on} · {nTurns} lượt
        </p>
      </div>

      <Tabs defaultValue="brief" className="flex min-h-0 flex-1 flex-col gap-0">
        <TabsList className="mx-3 mt-2 shrink-0">
          <TabsTrigger value="brief">Call Brief</TabsTrigger>
          <TabsTrigger value="timeline">Dòng thời gian</TabsTrigger>
        </TabsList>
        <TabsContent value="brief" className="min-h-0 flex-1">
          <ScrollArea className="h-full">
            <CallBriefPanel brief={brief} />
          </ScrollArea>
        </TabsContent>
        <TabsContent value="timeline" className="min-h-0 flex-1">
          <ScrollArea className="h-full">
            {!customerId ? (
              <p className="p-3 text-sm text-muted-foreground">Khách chưa nhận diện, chưa có bộ nhớ.</p>
            ) : timeline === null ? (
              <div className="flex flex-col gap-2 p-3">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : (
              <MemoryTimeline timeline={timeline} />
            )}
          </ScrollArea>
        </TabsContent>
      </Tabs>
    </div>
  )
}
