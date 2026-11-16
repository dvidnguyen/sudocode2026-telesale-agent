"use client"

import * as React from "react"

import { CatalogTab } from "@/components/knowledge/catalog-tab"
import { DocsTab } from "@/components/knowledge/docs-tab"
import { PlaybookTab } from "@/components/knowledge/playbook-tab"
import { SearchTab } from "@/components/knowledge/search-tab"
import { Badge } from "@/components/ui/badge"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { getCatalog, getChangelog, getPlaybook, listKbDocs } from "@/lib/api"
import { KB_STATUS_LABEL } from "@/lib/format"
import type { Catalog, ChangelogEntry, KbDoc, KbDocsResponse, Playbook } from "@/lib/types"

type Data = { docs: KbDoc[]; summary: KbDocsResponse["summary"]; playbook: Playbook; changelog: ChangelogEntry[]; catalog: Catalog }

// Tri thức: what the agent knows and where it comes from. Policy chunks carry a metadata layer the company owns
// (the BTC files are never edited); the playbook and the catalog are read-only views in M1.
export function KnowledgeScreen() {
  const [data, setData] = React.useState<Data | null>(null)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    let cancelled = false
    Promise.all([listKbDocs(), getPlaybook(), getChangelog(), getCatalog()])
      .then(([d, playbook, changelog, catalog]) => {
        if (!cancelled) setData({ docs: d.docs, summary: d.summary, playbook, changelog, catalog })
      })
      .catch(() => {
        if (!cancelled) setError("Không kết nối được gateway.")
      })
    return () => {
      cancelled = true
    }
  }, [])

  function replaceDoc(d: KbDoc) {
    setData((cur) => {
      if (!cur) return cur
      const docs = cur.docs.map((x) => (x.chunk_id === d.chunk_id ? { ...x, ...d } : x))
      const by_status = { hieu_luc: 0, het_hieu_luc: 0, noi_bo: 0, an: 0 }
      for (const x of docs) by_status[x.status] += 1
      return { ...cur, docs, summary: { ...cur.summary, by_status, edited: docs.filter((x) => x.source === "manual").length } }
    })
  }

  return (
    <ScrollArea className="min-h-0 min-w-0 flex-1">
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-4 p-4">
        <div>
          <h1 className="text-xl font-semibold">Tri thức</h1>
          <p className="text-sm text-muted-foreground">Những gì agent được biết: tài liệu chính sách (RAG) với lớp metadata của shop, luật ứng xử (playbook), catalog và khuyến mãi (tool). Gói BTC không bị sửa.</p>
        </div>
        {error ? <p className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{error}</p> : null}
        {!data ? (
          <Skeleton className="h-64" />
        ) : (
          <Tabs defaultValue="docs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <TabsList>
                <TabsTrigger value="docs">Tài liệu ({data.summary.total})</TabsTrigger>
                <TabsTrigger value="search">Thử tìm</TabsTrigger>
                <TabsTrigger value="playbook">Playbook</TabsTrigger>
                <TabsTrigger value="catalog">Catalog & KM</TabsTrigger>
              </TabsList>
              <div className="flex flex-wrap gap-1.5 text-xs">
                {(Object.keys(data.summary.by_status) as (keyof typeof data.summary.by_status)[]).map((s) => (
                  <Badge key={s} variant="outline">
                    {KB_STATUS_LABEL[s]} {data.summary.by_status[s]}
                  </Badge>
                ))}
                <Badge variant="secondary">đã sửa tay {data.summary.edited}</Badge>
              </div>
            </div>
            <TabsContent value="docs">
              <DocsTab docs={data.docs} onChange={replaceDoc} onError={setError} />
            </TabsContent>
            <TabsContent value="search">
              <SearchTab onError={setError} />
            </TabsContent>
            <TabsContent value="playbook">
              <PlaybookTab playbook={data.playbook} changelog={data.changelog} />
            </TabsContent>
            <TabsContent value="catalog">
              <CatalogTab catalog={data.catalog} />
            </TabsContent>
          </Tabs>
        )}
      </div>
    </ScrollArea>
  )
}
