"use client"

import * as React from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { ApiError, decideLesson, listLessons } from "@/lib/api"
import type { Lesson, LessonsView } from "@/lib/types"

const OBJECTION: Record<string, string> = {
  dat_qua: "Chê đắt",
  so_gia: "So giá",
  can_hoi_nguoi_nha: "Hỏi người nhà",
  chua_can: "Chưa cần",
  khong_tin: "Chưa tin",
}
const STATUS: Record<Lesson["status"], string> = {
  proposed: "Chờ duyệt",
  active: "Đang dùng",
  rejected: "Bị loại",
  retired: "Đã gỡ",
  rolled_back: "Tự quay lui",
}

// Lessons the agent wrote after calls. A person approves them; a round that got worse rolls its lessons back.
export function LessonsTab() {
  const [data, setData] = React.useState<LessonsView | null>(null)
  const [reviewer, setReviewer] = React.useState("")
  const [error, setError] = React.useState<string | null>(null)
  const [reloads, setReloads] = React.useState(0)

  React.useEffect(() => {
    let cancelled = false
    listLessons()
      .then((d) => !cancelled && setData(d))
      .catch((e: unknown) => !cancelled && setError(e instanceof ApiError ? e.message : "Không tải được bài học."))
    return () => {
      cancelled = true
    }
  }, [reloads])

  async function decide(id: string, status: "active" | "rejected" | "retired") {
    try {
      await decideLesson(id, { status, reviewer: reviewer.trim() })
      setError(null)
      setReloads((n) => n + 1)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Có lỗi xảy ra.")
    }
  }

  if (!data) return error ? <p className="text-sm text-destructive">{error}</p> : <Skeleton className="h-40 w-full" />
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        <Badge variant={data.in_prompt ? "default" : "outline"}>{data.in_prompt ? "Đang đưa vào prompt" : "Chưa đưa vào prompt"}</Badge>
        <span className="min-w-0 flex-1">Bài học chỉ dùng sau khi có người duyệt. Bài dạy hứa hẹn, có con số hoặc không có bằng chứng bị loại tự động.</span>
        <Input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Tên người duyệt" aria-label="Tên người duyệt" className="h-8 w-48" />
      </div>
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      {data.lessons.length === 0 ? <p className="text-sm text-muted-foreground">Chưa có bài học nào.</p> : null}
      <Table className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="w-32">Phản đối</TableHead>
            <TableHead>Bài học</TableHead>
            <TableHead className="hidden w-64 md:table-cell">Bằng chứng</TableHead>
            <TableHead className="w-28">Trạng thái</TableHead>
            <TableHead className="w-40" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.lessons.map((x) => (
            <TableRow key={x.id}>
              <TableCell>{OBJECTION[x.objection] ?? x.objection}</TableCell>
              <TableCell className="whitespace-normal">
                {x.lesson}
                {x.reasons.length ? <p className="mt-1 text-xs text-muted-foreground">{x.reasons.join("; ")}</p> : null}
              </TableCell>
              <TableCell className="hidden whitespace-normal text-xs text-muted-foreground md:table-cell">
                “{x.quote}” ({x.call}, lượt {x.turn})
              </TableCell>
              <TableCell>
                <Badge variant={x.status === "active" ? "default" : "outline"}>{STATUS[x.status]}</Badge>
                {x.reviewer ? <p className="mt-1 text-xs text-muted-foreground">{x.reviewer}</p> : null}
              </TableCell>
              <TableCell className="text-right">
                {x.status === "proposed" ? (
                  <>
                    <Button size="xs" onClick={() => void decide(x.id, "active")}>
                      Duyệt
                    </Button>{" "}
                    <Button size="xs" variant="outline" onClick={() => void decide(x.id, "rejected")}>
                      Loại
                    </Button>
                  </>
                ) : x.status === "active" ? (
                  <Button size="xs" variant="outline" onClick={() => void decide(x.id, "retired")}>
                    Gỡ
                  </Button>
                ) : null}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {data.rounds.length ? (
        <Card size="sm">
          <CardHeader>
            <CardTitle className="text-base">Các vòng đo</CardTitle>
            <CardDescription>Chỉ số tụt quá ngưỡng thì bài học mới của vòng đó bị gỡ.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-sm">
            {data.rounds.map((r) => (
              <div key={r.round} className="flex flex-wrap items-baseline gap-2">
                <span className="font-medium">Vòng {r.round}</span>
                <Badge variant={r.decision === "keep" ? "secondary" : "destructive"}>{r.decision === "keep" ? "Giữ" : "Quay lui"}</Badge>
                <span className="text-muted-foreground">
                  {r.note} · {r.lessons.length} bài đang dùng{r.rolled_back.length ? ` · gỡ ${r.rolled_back.join(", ")}` : ""}
                  {r.verdict?.reasons.length ? ` · ${r.verdict.reasons.join("; ")}` : ""}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}
    </div>
  )
}
