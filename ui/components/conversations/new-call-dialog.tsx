"use client"

import * as React from "react"
import { Plus } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import type { Identity } from "@/lib/types"

const DEFAULT_ON = "2026-10-15" // BTC reference_date, like the CLI --on
type Kind = "phone" | "zalo_id" | "fb_id"
const KIND_LABEL: Record<Kind, string> = { phone: "Số điện thoại (hotline)", zalo_id: "Zalo ID (Zalo OA)", fb_id: "Facebook ID (Fanpage)" }

// "Cuộc mới": who is calling (one identity) and on which day; the gateway resolves the customer and builds the brief.
export function NewCallDialog({ onStart, pending, error, initialOpen = false }: { onStart: (identity: Identity, on: string) => Promise<boolean>; pending: boolean; error: string | null; initialOpen?: boolean }) {
  const [open, setOpen] = React.useState(initialOpen)
  const [kind, setKind] = React.useState<Kind>("phone")
  const [value, setValue] = React.useState("")
  const [on, setOn] = React.useState(DEFAULT_ON)

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!value.trim()) return
    const ok = await onStart({ [kind]: value.trim() } as Identity, on)
    if (ok) {
      setOpen(false)
      setValue("")
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button size="sm" />}>
        <Plus data-icon="inline-start" />
        Cuộc mới
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={submit} noValidate>
          <DialogHeader>
            <DialogTitle>Cuộc gọi mới</DialogTitle>
            <DialogDescription>Khách gọi hoặc nhắn tới. Khách quen sẽ có Call Brief ngay.</DialogDescription>
          </DialogHeader>
          <FieldGroup className="py-4">
            <Field>
              <FieldLabel htmlFor="kind">Kênh định danh</FieldLabel>
              <Select items={KIND_LABEL} value={kind} onValueChange={(v) => setKind((v as Kind) ?? "phone")}>
                <SelectTrigger id="kind" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {(Object.keys(KIND_LABEL) as Kind[]).map((k) => (
                      <SelectItem key={k} value={k}>
                        {KIND_LABEL[k]}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <Field data-invalid={error ? true : undefined}>
              <FieldLabel htmlFor="identity">{kind === "phone" ? "Số điện thoại" : "ID"}</FieldLabel>
              <Input
                id="identity"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                inputMode={kind === "phone" ? "tel" : "text"}
                placeholder={kind === "phone" ? "0984726714" : "zalo_hoa_01"}
                autoFocus
                required
                aria-invalid={error ? true : undefined}
              />
              {error ? <FieldError>{error}</FieldError> : null}
            </Field>
            <Field>
              <FieldLabel htmlFor="on">Ngày gọi</FieldLabel>
              <Input id="on" type="date" value={on} onChange={(e) => setOn(e.target.value)} />
            </Field>
          </FieldGroup>
          <DialogFooter>
            <Button type="submit" disabled={pending || !value.trim()}>
              {pending ? <Spinner data-icon="inline-start" /> : null}
              Bắt đầu
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
