"use client"

import * as React from "react"
import Link from "next/link"

import { Badge } from "@/components/ui/badge"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { type CallbackList, listCallbacks } from "@/lib/callbacks"

type Filter = "all" | "upcoming" | "overdue"
const CALENDAR_LABEL: Record<string, string> = { synced: "Đã lên lịch team", moved: "Đã dời trên lịch", error: "Lỗi đồng bộ lịch" }

function when(iso: string): string {
  const [d, t] = iso.split("T")
  const [y, m, day] = d.split("-")
  return `${t} ${day}/${m}/${y}`
}

// Lịch gọi lại: the callbacks the agent booked (schedule.callback), by time. Read-only.
export function CallbacksScreen() {
  const [filter, setFilter] = React.useState<Filter>("all")
  const [data, setData] = React.useState<CallbackList | null>(null)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    let cancelled = false
    listCallbacks(filter === "all" ? undefined : filter)
      .then((r) => {
        if (!cancelled) {
          setData(r)
          setError(null)
        }
      })
      .catch(() => {
        if (!cancelled) setError("Không kết nối được gateway.")
      })
    return () => {
      cancelled = true
    }
  }, [filter])

  return (
    <ScrollArea className="min-h-0 min-w-0 flex-1">
      <div className="flex flex-col gap-4 p-4 pt-1">
        <div>
          <h1 className="font-semibold">Lịch gọi lại</h1>
          <p className="text-sm text-muted-foreground">Lịch agent đã hẹn với khách.</p>
        </div>
        <Tabs value={filter} onValueChange={(v) => setFilter(v as Filter)}>
          <TabsList>
            <TabsTrigger value="all">Tất cả</TabsTrigger>
            <TabsTrigger value="upcoming">Sắp tới</TabsTrigger>
            <TabsTrigger value="overdue">Quá hạn</TabsTrigger>
          </TabsList>
        </Tabs>
        {error ? <p className="text-sm text-destructive">{error}</p> : null}
        {!data && !error ? <Skeleton className="h-64" /> : null}
        {data && !data.items.length ? (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>Chưa có lịch gọi lại</EmptyTitle>
              <EmptyDescription>Agent chưa đặt lịch nào, hoặc không có lịch khớp bộ lọc.</EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : null}
        {data?.items.length ? (
          <Table className="table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead className="w-40">Giờ gọi</TableHead>
                <TableHead>Khách</TableHead>
                <TableHead className="hidden md:table-cell">Ghi chú</TableHead>
                <TableHead className="w-44">Trạng thái</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.items.map((c) => (
                <TableRow key={`${c.callback_id}-${c.created_at}`}>
                  <TableCell>
                    {when(c.callback_at)}
                    {c.moved_from ? <div className="text-xs text-muted-foreground">dời từ {when(c.moved_from)}</div> : null}
                  </TableCell>
                  <TableCell className="max-w-0 truncate">
                    {c.customer_id ? (
                      <Link className="underline-offset-2 hover:underline" href={`/customers?customer=${encodeURIComponent(c.customer_id)}`}>
                        {[c.honorific, c.name].filter(Boolean).join(" ")}
                      </Link>
                    ) : (
                      "Khách mới"
                    )}{" "}
                    <span className="text-xs text-muted-foreground">{c.phone ?? ""}</span>
                  </TableCell>
                  <TableCell className="hidden max-w-0 truncate md:table-cell">{c.note ?? "—"}</TableCell>
                  <TableCell>
                    <Badge variant={c.status === "overdue" ? "destructive" : "secondary"}>{c.status === "overdue" ? "Quá hạn" : "Sắp tới"}</Badge>
                    {c.calendar ? <div className="text-xs text-muted-foreground">{CALENDAR_LABEL[c.calendar]}</div> : null}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : null}
      </div>
    </ScrollArea>
  )
}
