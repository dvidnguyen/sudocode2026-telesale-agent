"use client"

import * as React from "react"
import { Check, Minus } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { ApiError, patchModel } from "@/lib/api"
import type { LlmModel } from "@/lib/types"

function PriceCell({ model, onSaved, onError }: { model: LlmModel; onSaved: (m: LlmModel) => void; onError: (msg: string) => void }) {
  const [pin, setPin] = React.useState(model.price_in?.toString() ?? "")
  const [pout, setPout] = React.useState(model.price_out?.toString() ?? "")
  const [saving, setSaving] = React.useState(false)
  const dirty = pin !== (model.price_in?.toString() ?? "") || pout !== (model.price_out?.toString() ?? "")

  async function save() {
    setSaving(true)
    try {
      onSaved(await patchModel(model.id, { price_in: pin === "" ? null : Number(pin), price_out: pout === "" ? null : Number(pout) }))
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không lưu được giá.")
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex items-center gap-1.5">
      <Input type="number" min={0} step="0.01" value={pin} onChange={(e) => setPin(e.target.value)} className="h-8 w-16 min-w-0 tabular-nums" aria-label="Giá vào / 1M" placeholder="–" />
      <Input type="number" min={0} step="0.01" value={pout} onChange={(e) => setPout(e.target.value)} className="h-8 w-16 min-w-0 tabular-nums" aria-label="Giá ra / 1M" placeholder="–" />
      <Button variant="outline" size="xs" onClick={() => void save()} disabled={!dirty || saving}>
        {saving ? <Spinner /> : "Lưu"}
      </Button>
    </div>
  )
}

// Tab Danh mục: one row per model; prices editable, enabled as a switch (the gateway refuses to switch off a
// model a role is using and says which).
export function CatalogTable({ models, onChange, onError }: { models: LlmModel[]; onChange: (m: LlmModel) => void; onError: (msg: string) => void }) {
  async function toggle(m: LlmModel, enabled: boolean) {
    try {
      onChange(await patchModel(m.id, { enabled }))
    } catch (e) {
      if (e instanceof ApiError && e.code === "model_in_use") onError(`Không tắt được ${m.provider}/${m.model}: ${e.message}. Đổi vai ở tab Runtime trước.`)
      else onError(e instanceof ApiError ? e.message : "Không đổi được trạng thái.")
    }
  }

  return (
    <Table className="table-fixed">
      <TableHeader>
        <TableRow>
          <TableHead className="w-24">Provider</TableHead>
          <TableHead>Model</TableHead>
          <TableHead className="hidden w-24 md:table-cell">Loại</TableHead>
          <TableHead className="hidden w-24 lg:table-cell">Tool-call</TableHead>
          <TableHead className="w-52">Giá / 1M (vào · ra, USD)</TableHead>
          <TableHead className="w-24">Trạng thái</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {models.map((m) => (
          <TableRow key={m.id}>
            <TableCell className="truncate text-muted-foreground">{m.provider}</TableCell>
            <TableCell className="max-w-0 whitespace-normal">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-medium">{m.model}</span>
                {m.source === "discovered" ? <Badge variant="outline">Mới phát hiện</Badge> : null}
                {m.note ? <span className="text-xs text-muted-foreground">{m.note}</span> : null}
              </div>
            </TableCell>
            <TableCell className="hidden md:table-cell">
              <Badge variant="secondary">{m.kind}</Badge>
            </TableCell>
            <TableCell className="hidden lg:table-cell">{m.tool_call ? <Badge variant="outline"><Check data-icon="inline-start" />Có</Badge> : <Badge variant="ghost"><Minus data-icon="inline-start" />Không</Badge>}</TableCell>
            <TableCell>{m.kind === "embedding" ? <span className="text-muted-foreground">chạy local</span> : <PriceCell key={`${m.id}-${m.updated_at}`} model={m} onSaved={onChange} onError={onError} />}</TableCell>
            <TableCell>
              <label className="flex items-center gap-2 text-sm">
                <Switch checked={m.enabled} onCheckedChange={(checked) => void toggle(m, checked)} aria-label={`Bật ${m.model}`} />
                {m.enabled ? "Bật" : "Tắt"}
              </label>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
