"use client"

import * as React from "react"

import { CatalogTable } from "@/components/models/catalog-table"
import { ProvidersTab } from "@/components/models/providers-tab"
import { RuntimeTab } from "@/components/models/runtime-tab"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { getRuntime, listModels, listProviders } from "@/lib/api"
import { usd } from "@/lib/format"
import type { LlmModel, ModelsSummary, ProviderStatus, RuntimeView } from "@/lib/types"

type Data = { models: LlmModel[]; summary: ModelsSummary; providers: ProviderStatus[]; runtime: RuntimeView }

function Tile({ label, value, hint }: { label: string; value: React.ReactNode; hint?: React.ReactNode }) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-2xl tabular-nums">{value}</CardTitle>
      </CardHeader>
      {hint ? <CardContent className="text-xs text-muted-foreground">{hint}</CardContent> : null}
    </Card>
  )
}

// "Mô hình & khoá": the catalog, provider health and which model each role runs on.
export function ModelsScreen() {
  const [data, setData] = React.useState<Data | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [reloads, setReloads] = React.useState(0)

  React.useEffect(() => {
    let cancelled = false
    Promise.all([listModels(), listProviders(), getRuntime()])
      .then(([m, providers, runtime]) => {
        if (!cancelled) setData({ models: m.models, summary: m.summary, providers, runtime })
      })
      .catch(() => {
        if (!cancelled) setError("Không kết nối được gateway.")
      })
    return () => {
      cancelled = true
    }
  }, [reloads])

  function replaceModel(m: LlmModel) {
    setData((d) => d && { ...d, models: d.models.some((x) => x.id === m.id) ? d.models.map((x) => (x.id === m.id ? m : x)) : [...d.models, m].sort((a, b) => `${a.provider}/${a.model}`.localeCompare(`${b.provider}/${b.model}`)) })
    setReloads((n) => n + 1) // tiles come from the server
  }

  return (
    <ScrollArea className="min-h-0 min-w-0 flex-1">
      <div className="flex flex-col gap-4 p-4">
        <div>
          <h1 className="text-xl font-semibold">Mô hình & khoá</h1>
          <p className="text-sm text-muted-foreground">Danh mục model, tình trạng provider và vai nào đang dùng model nào. Key chỉ nằm trong .env của máy chạy gateway.</p>
        </div>
        {error ? <p className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{error}</p> : null}
        {!data ? (
          <div className="grid gap-3 md:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-20" />
            ))}
          </div>
        ) : (
          <>
            <div className="grid gap-3 md:grid-cols-4">
              <Tile label="Tổng model" value={data.summary.total} />
              <Tile label="Model đang bật" value={data.summary.enabled} />
              <Tile
                label="Provider có key"
                value={data.summary.providers_with_key}
                hint={
                  <span className="flex items-center gap-3">
                    <span className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full bg-success" />ping ok {data.summary.providers_ok}</span>
                    <span className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full bg-destructive" />lỗi {data.summary.providers_failed}</span>
                    <span className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full bg-muted-foreground/40" />chưa kiểm {Math.max(0, data.summary.providers_with_key - data.summary.providers_ok - data.summary.providers_failed)}</span>
                  </span>
                }
              />
              <Tile label="Chi phí / cuộc" value={usd(data.summary.cost_per_call_usd)} hint={data.summary.calls_priced ? `trung bình ${data.summary.calls_priced} cuộc đã kết thúc có giá` : "cần giá model agent và cuộc đã kết thúc"} />
            </div>
            <Tabs defaultValue="catalog">
              <TabsList>
                <TabsTrigger value="catalog">Danh mục</TabsTrigger>
                <TabsTrigger value="providers">Provider</TabsTrigger>
                <TabsTrigger value="runtime">Runtime</TabsTrigger>
              </TabsList>
              <TabsContent value="catalog" className="rounded-lg border">
                <CatalogTable models={data.models} onChange={replaceModel} onError={setError} />
              </TabsContent>
              <TabsContent value="providers">
                <ProvidersTab
                  providers={data.providers}
                  onProvider={(p) => setData((d) => d && { ...d, providers: d.providers.map((x) => (x.name === p.name ? p : x)) })}
                  onModelAdded={replaceModel}
                  onError={setError}
                />
              </TabsContent>
              <TabsContent value="runtime">
                <RuntimeTab key={data.runtime.applied_at ?? "env"} view={data.runtime} models={data.models} onApplied={(v) => setData((d) => d && { ...d, runtime: v })} onError={setError} />
              </TabsContent>
            </Tabs>
          </>
        )}
      </div>
    </ScrollArea>
  )
}
