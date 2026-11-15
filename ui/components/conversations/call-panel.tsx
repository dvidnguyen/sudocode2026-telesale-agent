"use client"

import { Clock, Hash, MessageSquare, Phone, UserRound } from "lucide-react"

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

function Row({ icon: Icon, label, value }: { icon: React.ComponentType<{ className?: string }>; label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2.5 text-sm">
      <Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      <div className="flex min-w-0 flex-col">
        <span className="text-xs text-muted-foreground">{label}</span>
        <span className="truncate">{value}</span>
      </div>
    </div>
  )
}

// Right column: who the customer is and the call's facts (from the gateway), then the Call Brief and the
// memory timeline (from the agent). Nothing here is computed on the UI side.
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
  const name = who(customer)
  return (
    <ScrollArea className="h-full">
      <div className="flex flex-col gap-4 p-4">
        <div className="flex items-center gap-3">
          <Avatar className="size-11">
            <AvatarFallback className="text-base">{customer?.name ? initials(customer.name) : "?"}</AvatarFallback>
          </Avatar>
          <div className="flex min-w-0 flex-col">
            <span className="truncate font-semibold">{name}</span>
            <span className="text-xs text-muted-foreground">
              {customer?.status === "known" ? "Khách trong CRM" : customer?.status === "ambiguous" ? "SĐT dùng chung, chưa rõ ai" : "Chưa có trong CRM"}
            </span>
          </div>
        </div>
        <div className="rounded-lg bg-muted px-3 py-2 text-center text-sm font-medium">{ended ? STATUS_LABEL.ended : "Khách đang trên máy"}</div>

        <section className="flex flex-col gap-2.5">
          <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Thông tin liên hệ</h3>
          <Row icon={Phone} label={identity.phone ? "Điện thoại" : identity.zalo_id ? "Zalo ID" : "Facebook ID"} value={identityLabel(identity)} />
          {customer?.customer_id ? <Row icon={Hash} label="Mã khách" value={<span className="font-mono">{customer.customer_id}</span>} /> : null}
        </section>

        <section className="flex flex-col gap-2.5">
          <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Hội thoại</h3>
          <Row icon={MessageSquare} label="Kênh" value={CHANNEL_LABEL[channel] ?? channel} />
          <Row icon={UserRound} label="Phụ trách" value={assignee ?? "Chưa phân công"} />
          <Row icon={Clock} label="Bắt đầu" value={`${timeOfDay(startedAt)} · ngày gọi ${on} · ${nTurns} lượt`} />
          <div className="flex items-center gap-1.5">
            <Badge variant={ended ? "secondary" : "default"}>{ended ? STATUS_LABEL.ended : STATUS_LABEL.open}</Badge>
            {Object.keys(brief).length ? <Badge variant="outline">có Call Brief</Badge> : null}
          </div>
        </section>

        <Tabs defaultValue="brief" className="gap-0">
          <TabsList className="w-full">
            <TabsTrigger value="brief" className="flex-1">
              Call Brief
            </TabsTrigger>
            <TabsTrigger value="timeline" className="flex-1">
              Dòng thời gian
            </TabsTrigger>
          </TabsList>
          <TabsContent value="brief" className="-mx-4">
            <CallBriefPanel brief={brief} />
          </TabsContent>
          <TabsContent value="timeline" className="-mx-4">
            {!customerId ? (
              <p className="p-4 text-sm text-muted-foreground">Khách chưa nhận diện, chưa có bộ nhớ.</p>
            ) : timeline === null ? (
              <div className="flex flex-col gap-2 p-4">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : (
              <MemoryTimeline timeline={timeline} />
            )}
          </TabsContent>
        </Tabs>
      </div>
    </ScrollArea>
  )
}
