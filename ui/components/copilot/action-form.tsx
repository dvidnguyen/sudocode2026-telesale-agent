"use client"

import * as React from "react"
import { Check, Pencil, Sparkles, X } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { vnd } from "@/lib/format"
import type { CopilotAction, CopilotEdits, CopilotField } from "@/lib/types"
import { cn } from "@/lib/utils"

const PAYMENT_LABEL: Record<string, string> = { COD: "Trả khi nhận hàng (COD)", bank: "Chuyển khoản", momo: "MoMo", zalopay: "ZaloPay" }

function shown(f: CopilotField): string {
  if (f.edit === "payment") return PAYMENT_LABEL[f.value] ?? f.value
  if (f.key === "price_vnd" && /^\d+$/.test(f.value)) return vnd(Number(f.value))
  if (f.edit === "datetime") {
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})/.exec(f.value)
    if (m) return `${m[4]} ngày ${m[3]}/${m[2]}/${m[1]}`
  }
  return f.value
}

function Note({ text }: { text?: string }) {
  return text ? <span className="block text-xs text-(--warning)">{text}</span> : null
}

function FieldInput({ field, value, disabled, onChange }: { field: CopilotField; value: string; disabled: boolean; onChange: (v: string) => void }) {
  if (field.edit === "payment") {
    return (
      <Select items={PAYMENT_LABEL} value={value} onValueChange={(v) => v && onChange(v)} disabled={disabled}>
        <SelectTrigger className="w-full" aria-label={field.label}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            {Object.entries(PAYMENT_LABEL).map(([k, label]) => (
              <SelectItem key={k} value={k}>
                {label}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    )
  }
  return (
    <Input
      value={field.edit === "datetime" ? value.slice(0, 16) : value}
      type={field.edit === "int" ? "number" : field.edit === "datetime" ? "datetime-local" : "text"}
      min={field.edit === "int" ? 1 : undefined}
      onChange={(e) => onChange(e.target.value)}
      disabled={disabled}
      aria-label={field.label}
      className={cn("h-9 text-sm", field.edit === "int" && "w-24", field.edit === "datetime" && "w-56")}
    />
  )
}

// The write action(s) the agent wants to take: approve as they are, change the editable values first, or refuse.
export function ActionForm({ actions, busy, onDecide }: { actions: CopilotAction[]; busy: boolean; onDecide: (approve: boolean, reason: string, edits: CopilotEdits) => void }) {
  const [editing, setEditing] = React.useState(false)
  const [edits, setEdits] = React.useState<CopilotEdits>({})
  const [reason, setReason] = React.useState("")
  const canEdit = actions.some((a) => a.fields.some((f) => f.edit))
  const changed: CopilotEdits = {}
  for (const a of actions) {
    for (const f of a.fields) {
      const v = edits[a.id]?.[f.key]
      if (editing && v !== undefined && v.trim() !== f.value) changed[a.id] = { ...changed[a.id], [f.key]: v.trim() }
    }
  }
  const dirty = Object.keys(changed).length > 0

  return (
    <div className="flex flex-col gap-3 rounded-[16px] bg-(--surface) p-3">
      <div className="flex min-h-7 items-center justify-between gap-2">
        <p className="flex min-w-0 items-center gap-1.5 text-sm font-medium">
          <Sparkles className="size-4 shrink-0 text-(--link)" aria-hidden />
          <span className="truncate">{actions.map((a) => a.label).join(", ")}</span>
          <span className="shrink-0 font-normal text-muted-foreground">· chưa thực hiện</span>
        </p>
        {canEdit ? (
          <Button
            size="xs"
            variant="ghost"
            disabled={busy}
            onClick={() => {
              setEdits({})
              setEditing((e) => !e)
            }}
          >
            {editing ? <X data-icon="inline-start" /> : <Pencil data-icon="inline-start" />}
            {editing ? "Bỏ sửa" : "Sửa"}
          </Button>
        ) : null}
      </div>
      {actions.map((a) => (
        <dl key={a.id} className="grid grid-cols-[max-content_minmax(0,1fr)] items-baseline gap-x-4 gap-y-1.5 text-sm">
          {a.fields.map((f) =>
            editing && f.edit ? (
              <React.Fragment key={f.key}>
                <dt className="text-muted-foreground">{f.label}</dt>
                <dd>
                  <FieldInput
                    field={f}
                    value={edits[a.id]?.[f.key] ?? f.value}
                    disabled={busy}
                    onChange={(v) => setEdits((e) => ({ ...e, [a.id]: { ...e[a.id], [f.key]: v } }))}
                  />
                  <Note text={changed[a.id]?.[f.key] ? undefined : f.note} />
                </dd>
              </React.Fragment>
            ) : f.value || f.note ? (
              <React.Fragment key={f.key}>
                <dt className="text-muted-foreground">{f.label}</dt>
                <dd className="break-words">
                  {shown(f)}
                  <Note text={f.note} />
                </dd>
              </React.Fragment>
            ) : null,
          )}
        </dl>
      ))}
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={() => onDecide(true, "", changed)} disabled={busy}>
          {busy ? <Spinner data-icon="inline-start" /> : <Check data-icon="inline-start" />}
          {dirty ? "Duyệt bản đã sửa" : "Duyệt, thực hiện"}
        </Button>
        {editing ? null : (
          <>
            <Input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Lý do (tuỳ chọn)"
              aria-label="Lý do không duyệt"
              className="h-8 min-w-28 flex-1 text-sm"
              disabled={busy}
            />
            <Button size="sm" variant="outline" onClick={() => onDecide(false, reason, {})} disabled={busy}>
              <X data-icon="inline-start" />
              Không duyệt
            </Button>
          </>
        )}
      </div>
      <p className="text-xs text-muted-foreground">
        {editing ? "Sản phẩm và giá do agent tra, muốn đổi thì không duyệt và ghi lý do." : "Tự viết câu bên dưới và gửi thì thao tác này bị bỏ."}
      </p>
    </div>
  )
}
