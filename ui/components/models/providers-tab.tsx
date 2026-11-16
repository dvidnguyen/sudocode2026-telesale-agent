"use client"

import * as React from "react"
import { KeyRound, Plus, RadioTower } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { ApiError, addModel, pingProvider } from "@/lib/api"
import { ms, relativeTime } from "@/lib/format"
import type { LlmModel, ProviderStatus } from "@/lib/types"

// Tab Provider: key present or not (never the key), base URL, a manual ping, models the provider lists that are
// not in the catalog yet (one click adds them, switched off).
export function ProvidersTab({
  providers,
  onProvider,
  onModelAdded,
  onError,
}: {
  providers: ProviderStatus[]
  onProvider: (p: ProviderStatus) => void
  onModelAdded: (m: LlmModel) => void
  onError: (msg: string) => void
}) {
  const [pinging, setPinging] = React.useState<string | null>(null)
  const [adding, setAdding] = React.useState<string | null>(null)
  const [filter, setFilter] = React.useState<Record<string, string>>({})
  const SHOW = 12

  async function ping(name: string) {
    setPinging(name)
    try {
      onProvider(await pingProvider(name))
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không kiểm tra được provider.")
    } finally {
      setPinging(null)
    }
  }

  async function add(p: ProviderStatus, model: string) {
    setAdding(`${p.name}/${model}`)
    try {
      onModelAdded(await addModel({ provider: p.name, model, kind: p.kind, tool_call: p.kind === "chat", source: "discovered" }))
      onProvider({ ...p, last_ping: p.last_ping ? { ...p.last_ping, discovered: (p.last_ping.discovered ?? []).filter((m) => m !== model) } : null })
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không thêm được model.")
    } finally {
      setAdding(null)
    }
  }

  return (
    <div className="grid gap-3 md:grid-cols-2">
      {providers.map((p) => (
        <Card key={p.name} size="sm">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              {p.label}
              <Badge variant="secondary">{p.kind}</Badge>
            </CardTitle>
            <CardDescription className="truncate">{p.base_url || "chạy trên máy này"}</CardDescription>
            <CardAction>
              <Button variant="outline" size="sm" onClick={() => void ping(p.name)} disabled={pinging === p.name || !p.has_key}>
                {pinging === p.name ? <Spinner data-icon="inline-start" /> : <RadioTower data-icon="inline-start" />}
                Kiểm tra
              </Button>
            </CardAction>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-sm">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant={p.has_key ? "secondary" : "destructive"}>
                <KeyRound data-icon="inline-start" />
                {p.name === "local" ? "không cần key" : p.has_key ? "có key trong .env" : "chưa có key trong .env"}
              </Badge>
              <span className="text-muted-foreground">mặc định: {p.default_model}</span>
            </div>
            {p.last_ping ? (
              <p className={p.last_ping.ok ? "text-muted-foreground" : "text-destructive"}>
                {p.last_ping.ok ? `Ping ok · ${ms(p.last_ping.ms)}` : `Lỗi: ${p.last_ping.error}`} · {relativeTime(p.last_ping.at)}
              </p>
            ) : (
              <p className="text-muted-foreground">Chưa kiểm tra.</p>
            )}
            {p.last_ping?.discovered?.length ? (
              <div className="flex flex-col gap-1.5">
                <span className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                  Mới phát hiện · {p.last_ping.discovered.length} chưa có trong danh mục
                </span>
                {p.last_ping.discovered.length > SHOW ? (
                  <Input value={filter[p.name] ?? ""} onChange={(e) => setFilter({ ...filter, [p.name]: e.target.value })} placeholder="Lọc theo tên…" className="h-8" aria-label={`Lọc model ${p.label}`} />
                ) : null}
                <ul className="flex flex-col gap-1">
                  {p.last_ping.discovered
                    .filter((m) => m.includes((filter[p.name] ?? "").trim().toLowerCase()))
                    .slice(0, SHOW)
                    .map((m) => (
                    <li key={m} className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs">{m}</span>
                      <Button variant="ghost" size="xs" onClick={() => void add(p, m)} disabled={adding === `${p.name}/${m}`}>
                        {adding === `${p.name}/${m}` ? <Spinner data-icon="inline-start" /> : <Plus data-icon="inline-start" />}
                        Thêm
                      </Button>
                    </li>
                  ))}
                </ul>
                {p.last_ping.discovered.filter((m) => m.includes((filter[p.name] ?? "").trim().toLowerCase())).length > SHOW ? (
                  <span className="text-xs text-muted-foreground">Hiện {SHOW} đầu, gõ để lọc tiếp.</span>
                ) : null}
              </div>
            ) : null}
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
