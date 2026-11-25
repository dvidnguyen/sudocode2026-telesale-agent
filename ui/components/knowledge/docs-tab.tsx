"use client"

import * as React from "react"
import { Pencil, Save } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import { ApiError, patchKbDoc } from "@/lib/api"
import { KB_STATUS_LABEL, KB_STATUS_VARIANT } from "@/lib/format"
import type { KbDoc, KbStatus } from "@/lib/types"
import { Search } from "lucide-react"

const STATUSES: KbStatus[] = ["hieu_luc", "het_hieu_luc", "noi_bo", "an"]

function Editor({ doc, onSaved, onClose, onError }: { doc: KbDoc; onSaved: (d: KbDoc) => void; onClose: () => void; onError: (m: string) => void }) {
  const [status, setStatus] = React.useState<KbStatus>(doc.status)
  const [from, setFrom] = React.useState(doc.effective_from ?? "")
  const [to, setTo] = React.useState(doc.effective_to ?? "")
  const [rewrite, setRewrite] = React.useState(doc.rewrite_text ?? "")
  const [note, setNote] = React.useState(doc.note ?? "")
  const [saving, setSaving] = React.useState(false)

  async function save() {
    setSaving(true)
    const clear: string[] = []
    const body: Parameters<typeof patchKbDoc>[1] = { status, clear }
    if (from) body.effective_from = from
    else clear.push("effective_from")
    if (to) body.effective_to = to
    else clear.push("effective_to")
    if (rewrite.trim()) body.rewrite_text = rewrite.trim()
    else clear.push("rewrite_text")
    if (note.trim()) body.note = note.trim()
    else clear.push("note")
    try {
      onSaved(await patchKbDoc(doc.chunk_id, body))
      onClose()
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không lưu được.")
    } finally {
      setSaving(false)
    }
  }

  return (
    <SheetContent className="flex w-full flex-col gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-2xl">
      <SheetHeader>
        <SheetTitle>
          <span className="font-mono">{doc.chunk_id}</span> · {doc.title}
        </SheetTitle>
        <SheetDescription>{doc.source_file}</SheetDescription>
      </SheetHeader>
      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-auto px-4">
        <p className="rounded-lg bg-muted p-3 text-sm whitespace-pre-wrap">{doc.text}</p>
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="kb-status">Trạng thái</FieldLabel>
            <Select items={Object.fromEntries(STATUSES.map((s) => [s, KB_STATUS_LABEL[s]]))} value={status} onValueChange={(v) => v && setStatus(v as KbStatus)}>
              <SelectTrigger id="kb-status" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {STATUSES.map((s) => (
                    <SelectItem key={s} value={s}>
                      {KB_STATUS_LABEL[s]}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
            <FieldDescription>Nội bộ: không bao giờ đưa cho agent. Hết hiệu lực: chỉ khi khách nêu ngày đơn cũ. Ẩn: bỏ hẳn khỏi tìm kiếm.</FieldDescription>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field>
              <FieldLabel htmlFor="kb-from">Hiệu lực từ</FieldLabel>
              <Input id="kb-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
            </Field>
            <Field>
              <FieldLabel htmlFor="kb-to">Hiệu lực đến</FieldLabel>
              <Input id="kb-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
            </Field>
          </div>
          <Field>
            <FieldLabel htmlFor="kb-rewrite">Đoạn thay thế khi đưa cho agent</FieldLabel>
            <Textarea id="kb-rewrite" value={rewrite} onChange={(e) => setRewrite(e.target.value)} rows={3} placeholder="Để trống = đưa nguyên văn" />
            <FieldDescription>Dùng khi chunk chứa số nội bộ (giá sàn) nhưng luật ứng xử vẫn cần có mặt.</FieldDescription>
          </Field>
          <Field>
            <FieldLabel htmlFor="kb-note">Ghi chú</FieldLabel>
            <Textarea id="kb-note" value={note} onChange={(e) => setNote(e.target.value)} rows={2} />
          </Field>
        </FieldGroup>
      </div>
      <SheetFooter>
        <Button onClick={() => void save()} disabled={saving}>
          {saving ? <Spinner data-icon="inline-start" /> : <Save data-icon="inline-start" />}
          Lưu
        </Button>
      </SheetFooter>
    </SheetContent>
  )
}

// Tab Tài liệu: the 99 policy chunks with their metadata; filters by file / status / text; edit in a side sheet.
export function DocsTab({ docs, onChange, onError }: { docs: KbDoc[]; onChange: (d: KbDoc) => void; onError: (m: string) => void }) {
  const [file, setFile] = React.useState("all")
  const [status, setStatus] = React.useState("all")
  const [q, setQ] = React.useState("")
  const [editing, setEditing] = React.useState<KbDoc | null>(null)
  const files = React.useMemo(() => [...new Set(docs.map((d) => d.source_file))], [docs])
  const fileItems = Object.fromEntries([["all", "Mọi file"], ...files.map((f) => [f, f])]) as Record<string, string>
  const statusItems = Object.fromEntries([["all", "Mọi trạng thái"], ...STATUSES.map((s) => [s, KB_STATUS_LABEL[s]])]) as Record<string, string>
  const needle = q.trim().toLowerCase()
  const shown = docs.filter(
    (d) => (file === "all" || d.source_file === file) && (status === "all" || d.status === status) && (!needle || `${d.chunk_id} ${d.title} ${d.text}`.toLowerCase().includes(needle)),
  )

  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-2 md:grid-cols-[1fr_220px_180px]">
        <InputGroup>
          <InputGroupAddon>
            <Search />
          </InputGroupAddon>
          <InputGroupInput type="text" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm theo mã, tiêu đề, nội dung…" aria-label="Tìm chunk" />
        </InputGroup>
        <Select items={fileItems} value={file} onValueChange={(v) => setFile(v ?? "all")}>
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc file">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {Object.keys(fileItems).map((k) => (
                <SelectItem key={k} value={k}>
                  {fileItems[k]}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select items={statusItems} value={status} onValueChange={(v) => setStatus(v ?? "all")}>
          <SelectTrigger className="w-full min-w-0" aria-label="Lọc trạng thái">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {Object.keys(statusItems).map((k) => (
                <SelectItem key={k} value={k}>
                  {statusItems[k]}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>
      <div className="pane overflow-hidden px-2 py-1.5">
        <Table className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead className="w-24">Mã</TableHead>
              <TableHead className="w-[38%]">Tiêu đề · nội dung</TableHead>
              <TableHead className="hidden w-44 lg:table-cell">File</TableHead>
              <TableHead className="w-32">Trạng thái</TableHead>
              <TableHead className="hidden w-40 md:table-cell">Hiệu lực</TableHead>
              <TableHead className="hidden xl:table-cell">Ghi chú</TableHead>
              <TableHead className="w-12" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((d) => (
              <TableRow key={d.chunk_id} className="align-top">
                <TableCell className="font-mono text-xs">{d.chunk_id}</TableCell>
                <TableCell className="max-w-0 whitespace-normal">
                  <div className="truncate font-medium" title={d.title}>{d.title}</div>
                  <div className="truncate text-xs text-muted-foreground" title={d.text}>{d.text}</div>
                </TableCell>
                <TableCell className="hidden max-w-0 truncate text-xs text-muted-foreground lg:table-cell" title={d.source_file}>{d.source_file.replace(/\.md$/, "")}</TableCell>
                <TableCell className="whitespace-normal">
                  <Badge variant={KB_STATUS_VARIANT[d.status]}>{KB_STATUS_LABEL[d.status]}</Badge>
                  {d.rewrite_text ? <Badge variant="outline" className="mt-1">có đoạn thay thế</Badge> : null}
                </TableCell>
                <TableCell className="hidden text-xs tabular-nums md:table-cell">
                  {d.effective_from || d.effective_to ? `${d.effective_from ?? "…"} → ${d.effective_to ?? "nay"}` : <span className="text-muted-foreground">–</span>}
                </TableCell>
                <TableCell className="hidden max-w-0 text-xs whitespace-normal text-muted-foreground xl:table-cell">
                  <span className="line-clamp-2">{d.note}</span>
                  {d.source === "manual" ? <span className="block">sửa bởi {d.updated_by ?? "?"} · {d.updated_at?.slice(0, 16)}</span> : null}
                </TableCell>
                <TableCell>
                  <Button variant="ghost" size="icon-sm" onClick={() => setEditing(d)} aria-label={`Sửa ${d.chunk_id}`}>
                    <Pencil />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {shown.length === 0 ? <p className="p-4 text-sm text-muted-foreground">Không có chunk nào khớp.</p> : null}
      </div>
      <Sheet open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        {editing ? <Editor key={editing.chunk_id} doc={editing} onSaved={onChange} onClose={() => setEditing(null)} onError={onError} /> : null}
      </Sheet>
    </div>
  )
}
