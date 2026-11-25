"use client"

import * as React from "react"
import { Search } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { ApiError, searchKb } from "@/lib/api"
import { KB_STATUS_LABEL, KB_STATUS_VARIANT, ms } from "@/lib/format"
import type { KbSearch } from "@/lib/types"

// Tab Thử tìm: run the agent's retriever on a customer line; see what it keeps and why the rest was dropped.
export function SearchTab({ onError }: { onError: (m: string) => void }) {
  const [q, setQ] = React.useState("")
  const [busy, setBusy] = React.useState(false)
  const [result, setResult] = React.useState<KbSearch | null>(null)

  async function run() {
    if (q.trim().length < 2) return
    setBusy(true)
    try {
      setResult(await searchKb(q.trim()))
    } catch (e) {
      onError(e instanceof ApiError ? (e.code === "rag_off" ? "RAG đang tắt, bật ở Cài đặt rồi thử lại." : e.message) : "Không tìm được.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          void run()
        }}
      >
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Gõ đúng câu khách sẽ nói, ví dụ: đơn tạo 28/09 giờ đổi trả được không em" aria-label="Câu thử" />
        <Button type="submit" disabled={busy || q.trim().length < 2}>
          {busy ? <Spinner data-icon="inline-start" /> : <Search data-icon="inline-start" />}
          Thử tìm
        </Button>
      </form>
      <p className="text-xs text-muted-foreground">Chạy đúng retriever và luật lọc agent đang dùng (ngưỡng điểm, nội bộ, bản cũ theo cue). Cột “Metadata” là trạng thái ở tab Tài liệu, để thấy chỗ hai bên lệch nhau.</p>
      {result ? (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span>
              Agent nhận <strong>{result.kept.length}</strong> chunk
            </span>
            {result.kept.map((id) => (
              <Badge key={id} variant="secondary" className="font-mono">
                {id}
              </Badge>
            ))}
            {result.old_wanted ? <Badge variant="outline">câu có cue bản cũ / ngày đơn</Badge> : null}
            <span className="text-muted-foreground">· {ms(result.ms)}</span>
          </div>
          <div className="pane overflow-hidden px-2 py-1.5">
            <Table className="table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead className="w-24">Mã</TableHead>
                  <TableHead className="w-[45%]">Chunk</TableHead>
                  <TableHead className="w-20 text-right">Điểm</TableHead>
                  <TableHead className="w-56">Agent</TableHead>
                  <TableHead className="hidden w-32 md:table-cell">Metadata</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {result.candidates.map((c) => (
                  <TableRow key={c.chunk_id} className={c.kept ? undefined : "text-muted-foreground"}>
                    <TableCell className="font-mono text-xs">{c.chunk_id}</TableCell>
                    <TableCell className="max-w-0 whitespace-normal">
                      <div className="truncate font-medium" title={c.title}>{c.title}</div>
                      <div className="line-clamp-2 text-xs" title={c.text}>{c.text}</div>
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{c.score.toFixed(2)}</TableCell>
                    <TableCell className="whitespace-normal">{c.kept ? <Badge>đưa cho agent</Badge> : <span className="text-xs">loại: {c.reason}</span>}</TableCell>
                    <TableCell className="hidden md:table-cell">
                      <Badge variant={KB_STATUS_VARIANT[c.meta_status]}>{KB_STATUS_LABEL[c.meta_status]}</Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </>
      ) : null}
    </div>
  )
}
