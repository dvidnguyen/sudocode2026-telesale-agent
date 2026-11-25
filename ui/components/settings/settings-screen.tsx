"use client"

import * as React from "react"
import { Save } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import { Spinner } from "@/components/ui/spinner"
import { ApiError, getRuntime, putRuntime } from "@/lib/api"
import type { RuntimeDoc, RuntimeView } from "@/lib/types"

// Cài đặt: the switches of the runtime config (models live on the Models page). New calls only.
export function SettingsScreen() {
  const [view, setView] = React.useState<RuntimeView | null>(null)
  const [draft, setDraft] = React.useState<RuntimeDoc["switches"] | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [saving, setSaving] = React.useState(false)

  React.useEffect(() => {
    let cancelled = false
    getRuntime()
      .then((v) => {
        if (cancelled) return
        setView(v)
        setDraft(v.runtime.switches)
      })
      .catch(() => {
        if (!cancelled) setError("Không kết nối được gateway.")
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function save() {
    if (!view || !draft) return
    setSaving(true)
    try {
      const v = await putRuntime({ ...view.runtime, switches: draft })
      setView(v)
      setDraft(v.runtime.switches)
      setError(null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Không lưu được.")
    } finally {
      setSaving(false)
    }
  }

  const dirty = view && draft && JSON.stringify(draft) !== JSON.stringify(view.runtime.switches)
  return (
    <div className="flex max-w-xl flex-col gap-4 p-4 pt-1">
      <div>
        <h1 className="font-semibold">Cài đặt</h1>
        <p className="text-sm text-muted-foreground">Công tắc của harness. Áp cho cuộc mới; model của từng vai chỉnh ở mục Models.</p>
      </div>
      {error ? <p className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{error}</p> : null}
      {!draft ? (
        <Skeleton className="h-40" />
      ) : (
        <FieldGroup className="pane p-5">
          <Field orientation="horizontal">
            <div className="flex flex-col gap-0.5">
              <FieldLabel htmlFor="memory">Bộ nhớ dài hạn</FieldLabel>
              <FieldDescription>Tắt = cấu hình baseline_no_memory của BTC: không Call Brief, không ghi cuối cuộc.</FieldDescription>
            </div>
            <Switch id="memory" checked={draft.memory_enabled} onCheckedChange={(c) => setDraft({ ...draft, memory_enabled: c })} />
          </Field>
          <Field orientation="horizontal">
            <div className="flex flex-col gap-0.5">
              <FieldLabel htmlFor="rag">RAG chính sách</FieldLabel>
              <FieldDescription>Tìm tài liệu chính sách mỗi lượt (sparse_colbert, cần Qdrant). Tắt = agent chỉ có playbook.</FieldDescription>
            </div>
            <Switch id="rag" checked={draft.rag !== "none"} onCheckedChange={(c) => setDraft({ ...draft, rag: c ? "sparse_colbert" : "none" })} />
          </Field>
          <Field orientation="horizontal">
            <div className="flex flex-col gap-0.5">
              <FieldLabel htmlFor="filler">Câu chờ của harness</FieldLabel>
              <FieldDescription>Nói “Dạ, em kiểm tra ngay ạ” ngay khi câu khách cần tra tool, trước khi model trả lời.</FieldDescription>
            </div>
            <Switch id="filler" checked={draft.filler} onCheckedChange={(c) => setDraft({ ...draft, filler: c })} />
          </Field>
          <div>
            <Button onClick={() => void save()} disabled={!dirty || saving}>
              {saving ? <Spinner data-icon="inline-start" /> : <Save data-icon="inline-start" />}
              Lưu cho cuộc mới
            </Button>
          </div>
        </FieldGroup>
      )}
    </div>
  )
}
