"use client"

import * as React from "react"
import { useSearchParams } from "next/navigation"
import { Search } from "lucide-react"

import { MemoryTimeline } from "@/components/timeline/memory-timeline"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { getTimeline } from "@/lib/api"
import { type CustomerDetail, type CustomerRow, forgetCustomer, forgetFact, getCustomer, listCustomers } from "@/lib/customers"
import { OUTCOME_LABEL } from "@/lib/format"
import type { Timeline } from "@/lib/types"

const REGION_LABEL: Record<string, string> = { bac: "miền Bắc", nam: "miền Nam", trung: "miền Trung" }

const FACT_LABEL: Record<string, string> = {
  honorific: "Xưng hô",
  address: "Địa chỉ",
  payment: "Thanh toán",
  has_children: "Nhà có trẻ nhỏ",
  size: "Size",
  room_area_m2: "Diện tích phòng (m²)",
  color: "Màu",
  budget_vnd: "Ngân sách (đ)",
  decision_maker: "Người quyết định",
  skin_type: "Loại da",
  avoid_fragrance: "Không thích mùi hương",
}

function who(c: { name: string | null; honorific: string | null; customer_id: string }): string {
  return c.name ? [c.honorific, c.name].filter(Boolean).join(" ") : c.customer_id
}

type Pending = { kind: "fact"; key: string } | { kind: "all" } | null

function Detail({ id }: { id: string }) {
  const [detail, setDetail] = React.useState<CustomerDetail | null>(null)
  const [timeline, setTimeline] = React.useState<Timeline | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [pending, setPending] = React.useState<Pending>(null)
  const [busy, setBusy] = React.useState(false)
  const [version, setVersion] = React.useState(0)

  React.useEffect(() => {
    let cancelled = false
    Promise.all([getCustomer(id), getTimeline(id)])
      .then(([d, t]) => {
        if (!cancelled) {
          setDetail(d)
          setTimeline(t)
          setError(null)
        }
      })
      .catch(() => {
        if (!cancelled) setError("Không tải được hồ sơ khách.")
      })
    return () => {
      cancelled = true
    }
  }, [id, version])

  async function confirmDelete() {
    if (!pending) return
    setBusy(true)
    try {
      if (pending.kind === "all") await forgetCustomer(id)
      else await forgetFact(id, pending.key)
      setPending(null)
      setVersion((v) => v + 1)
    } catch {
      setError("Không xóa được dữ liệu. Kiểm tra quyền supervisor.")
    } finally {
      setBusy(false)
    }
  }

  if (error) return <p className="p-4 text-sm text-destructive">{error}</p>
  if (!detail || !timeline) return <Skeleton className="m-4 h-64" />
  return (
    <ScrollArea className="min-h-0 flex-1">
      <div className="flex flex-col gap-6 p-4 text-sm">
        {detail.forgotten_on ? (
          <p className="rounded-md border p-3 text-muted-foreground">Khách đã yêu cầu xóa dữ liệu ngày {detail.forgotten_on} (QT-06). Hồ sơ và lịch sử tư vấn đã xóa.</p>
        ) : null}
        <section className="flex flex-col gap-2">
          <h3 className="font-medium">Hồ sơ</h3>
          {detail.facts.length ? (
            <Table className="table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead className="w-1/3">Thông tin</TableHead>
                  <TableHead>Giá trị</TableHead>
                  <TableHead className="w-48">Tuổi / hạn</TableHead>
                  <TableHead className="w-16" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {detail.facts.map((f) => (
                  <TableRow key={f.key}>
                    <TableCell>{FACT_LABEL[f.key] ?? f.key}</TableCell>
                    <TableCell className="max-w-0 truncate">{f.value}</TableCell>
                    <TableCell>
                      {f.stale ? <Badge variant="destructive">Hết hạn</Badge> : null}
                      <span className="text-muted-foreground">
                        {" "}
                        {f.age_days} ngày{f.ttl_days ? ` / ${f.ttl_days}` : ""}
                      </span>
                    </TableCell>
                    <TableCell>
                      <Button variant="ghost" size="sm" onClick={() => setPending({ kind: "fact", key: f.key })}>
                        Xóa
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">Chưa có thông tin nào được lưu.</p>
          )}
          {detail.superseded.length ? (
            <p className="text-xs text-muted-foreground">
              Đã thay bằng giá trị mới: {detail.superseded.map((s) => `${FACT_LABEL[s.key] ?? s.key} ${s.value} (${s.observed_at})`).join(" · ")}
            </p>
          ) : null}
        </section>
        {detail.open_items.length ? (
          <section className="flex flex-col gap-2">
            <h3 className="font-medium">Việc còn mở</h3>
            <ul className="list-disc pl-5">
              {detail.open_items.map((it, i) => (
                <li key={i}>{String(it.text ?? it.type ?? "")}</li>
              ))}
            </ul>
          </section>
        ) : null}
        {detail.orders.length ? (
          <section className="flex flex-col gap-2">
            <h3 className="font-medium">Đơn hàng</h3>
            <p>{detail.orders.map((o) => `${o.order_id} (${o.status})`).join(" · ")}</p>
          </section>
        ) : null}
        <section className="flex flex-col gap-2">
          <h3 className="font-medium">Lịch sử các cuộc</h3>
          <MemoryTimeline timeline={timeline} />
        </section>
        {!detail.forgotten_on ? (
          <section className="flex flex-col gap-2 border-t pt-4">
            <h3 className="font-medium">Xóa dữ liệu (QT-06)</h3>
            <p className="text-muted-foreground">
              Xóa hồ sơ và toàn bộ lịch sử tư vấn của khách. Thao tác không hoàn tác được; lịch sử CRM trước ngày xóa
              sẽ không được nạp lại.
            </p>
            <Button variant="destructive" className="w-fit" onClick={() => setPending({ kind: "all" })}>
              Xóa toàn bộ dữ liệu
            </Button>
          </section>
        ) : null}
        <Dialog open={pending !== null} onOpenChange={(v) => !v && !busy && setPending(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{pending?.kind === "all" ? "Xóa toàn bộ dữ liệu của khách?" : "Xóa thông tin này?"}</DialogTitle>
              <DialogDescription>
                {pending?.kind === "all"
                  ? `Hồ sơ và lịch sử của ${id} sẽ bị xóa (QT-06). Không hoàn tác được.`
                  : `Thông tin "${pending?.kind === "fact" ? (FACT_LABEL[pending.key] ?? pending.key) : ""}" sẽ bị xóa khỏi hồ sơ.`}
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant="outline" disabled={busy} onClick={() => setPending(null)}>
                Hủy
              </Button>
              <Button variant="destructive" disabled={busy} onClick={confirmDelete}>
                {busy ? "Đang xóa…" : "Xác nhận xóa"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </ScrollArea>
  )
}

// Khách hàng: who the system knows, what it remembers and which remembered facts passed their TTL (re-ask them).
export function CustomersScreen() {
  const [rows, setRows] = React.useState<CustomerRow[] | null>(null)
  const [q, setQ] = React.useState("")
  const [error, setError] = React.useState<string | null>(null)
  const [picked, setPicked] = React.useState<string | null>(null)
  const [closed, setClosed] = React.useState(false)
  // `/customers?customer=C001` (the callbacks page links here) opens that profile. Closing keeps the id, so the profile
  // stays on screen while the sheet slides away.
  const fromUrl = useSearchParams().get("customer")
  const open = picked ?? fromUrl

  React.useEffect(() => {
    let cancelled = false
    const t = setTimeout(() => {
      listCustomers(q)
        .then((r) => {
          if (!cancelled) {
            setRows(r.items)
            setError(null)
          }
        })
        .catch(() => {
          if (!cancelled) setError("Không kết nối được gateway.")
        })
    }, 200)
    return () => {
      cancelled = true
      clearTimeout(t)
    }
  }, [q])

  return (
    <ScrollArea className="min-h-0 min-w-0 flex-1">
      <div className="flex flex-col gap-4 p-4 pt-1">
        <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-semibold">Khách hàng</h1>
          <p className="text-sm text-muted-foreground">Ai hệ thống đã biết, đang nhớ gì, thông tin nào quá hạn cần hỏi lại.</p>
        </div>
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
          <Input className="pl-8" placeholder="Tìm theo tên, mã khách hoặc SĐT" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        </div>
        {error ? <p className="text-sm text-destructive">{error}</p> : null}
        {!rows && !error ? <Skeleton className="h-64" /> : null}
        {rows && !rows.length ? (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>Không có khách nào</EmptyTitle>
              <EmptyDescription>Chưa có khách khớp, hoặc bộ nhớ dài hạn đang tắt.</EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : null}
        {rows?.length ? (
          <Table className="table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead>Khách</TableHead>
                <TableHead className="hidden w-32 md:table-cell">SĐT</TableHead>
                <TableHead className="w-20">Số cuộc</TableHead>
                <TableHead className="hidden w-52 md:table-cell">Cuộc gần nhất</TableHead>
                <TableHead className="w-48">Hồ sơ</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((c) => (
                <TableRow key={c.customer_id} className="cursor-pointer" onClick={() => {
                    setPicked(c.customer_id)
                    setClosed(false)
                  }}
                >
                  <TableCell className="max-w-0 truncate">
                    {who(c)} <span className="text-xs text-muted-foreground">{c.customer_id}</span>
                    {c.source === "new" ? <Badge variant="outline" className="ml-2">Khách mới</Badge> : null}
                  </TableCell>
                  <TableCell className="hidden md:table-cell">{c.phone ?? "—"}</TableCell>
                  <TableCell>{c.n_calls}</TableCell>
                  <TableCell className="hidden md:table-cell">
                    {c.last_call ? `${c.last_call}${c.last_outcome ? ` · ${OUTCOME_LABEL[c.last_outcome] ?? c.last_outcome}` : ""}` : "—"}
                  </TableCell>
                  <TableCell>
                    {c.forgotten ? <Badge variant="outline">Đã xóa</Badge> : `${c.n_facts} thông tin`}
                    {c.n_stale ? <Badge variant="destructive" className="ml-1">{c.n_stale} hết hạn</Badge> : null}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : null}
      </div>
      <Sheet open={Boolean(open) && !closed} onOpenChange={(v) => !v && setClosed(true)}>
        <SheetContent className="flex w-full flex-col gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-2xl">
          <SheetHeader>
            <SheetTitle>{open && rows ? who(rows.find((c) => c.customer_id === open) ?? { name: null, honorific: null, customer_id: open }) : ""}</SheetTitle>
            <SheetDescription>
              {open}
              {rows?.find((c) => c.customer_id === open)?.region
                ? ` · ${REGION_LABEL[rows.find((c) => c.customer_id === open)?.region ?? ""] ?? rows.find((c) => c.customer_id === open)?.region}`
                : ""}
            </SheetDescription>
          </SheetHeader>
          {open ? <Detail key={open} id={open} /> : null}
        </SheetContent>
      </Sheet>
    </ScrollArea>
  )
}
