"use client"

import * as React from "react"
import { Dices, Mic, Play, RotateCcw, Save } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { ApiError, getRuntime, listModels, patchModel, putRuntime } from "@/lib/api"
import { asrTest, freshIdentity, resetMemory, setAsr, type AsrState, type Channel, type ConsoleOptions } from "@/lib/console"
import type { Identity, LlmModel, RuntimeView } from "@/lib/types"

const TEST_PROVIDERS = ["openai", "deepseek"] // the test site switches between these two only

export type VoiceInput = "browser" | "server"
export type StartConfig = { identity: Identity; on: string; channel: string; mode: "chat" | "voice"; voiceInput: VoiceInput }

function Pick({ id, value, items, onChange, disabled }: { id: string; value: string; items: Record<string, string>; onChange: (v: string) => void; disabled?: boolean }) {
  return (
    <Select items={items} value={value} onValueChange={(v) => v && onChange(v)} disabled={disabled}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {Object.keys(items).map((k) => (
            <SelectItem key={k} value={k}>
              {items[k]}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}

function errorText(e: unknown) {
  return e instanceof ApiError ? e.message : "Có lỗi xảy ra."
}

// ASR model of the voice runtime + one-utterance test (upload a WAV, see what it hears and how long it took).
function AsrBox({ asr, onChange, onError }: { asr: AsrState; onChange: (a: AsrState) => void; onError: (m: string) => void }) {
  const [busy, setBusy] = React.useState(false)
  const [result, setResult] = React.useState<string | null>(null)
  async function swap(model: string) {
    setBusy(true)
    try {
      onChange(await setAsr(model))
      setResult(null)
    } catch (e) {
      onError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  async function test(file: File | undefined) {
    if (!file) return
    setBusy(true)
    setResult(null)
    try {
      const r = await asrTest(file)
      setResult(r.error ? `Lỗi: ${r.error}` : `“${r.text || "(không nghe rõ)"}” · ${r.asr_ms} ms · ${r.audio_s}s audio · ${r.model}`)
    } catch (e) {
      onError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Field>
      <FieldLabel htmlFor="asr">Model ASR (voice)</FieldLabel>
      <Pick id="asr" value={asr.current ?? ""} items={Object.fromEntries(asr.options.map((o) => [o.id, `${o.id} · ${o.model_id}`]))} onChange={(v) => void swap(v)} disabled={busy} />
      <FieldDescription>
        {asr.error
          ? `Cấu hình ASR trong .env lỗi (${asr.error}). Chọn một model để dùng thay.`
          : `${asr.device}, ${asr.loaded ? "đã nạp" : "chưa nạp (nạp ở lần nghe đầu, ~40 giây)"}. Đổi model áp cho mọi cuộc voice.`}
      </FieldDescription>
      <label className="flex cursor-pointer items-center gap-2 text-sm text-muted-foreground">
        <Mic className="size-4" />
        <span>Thử nghe file WAV</span>
        <input type="file" accept="audio/wav,.wav" className="sr-only" disabled={busy} onChange={(e) => void test(e.target.files?.[0])} />
        {busy ? <Spinner /> : null}
      </label>
      {result ? <p className="rounded-md bg-muted px-2 py-1 text-xs">{result}</p> : null}
    </Field>
  )
}

// Wipe what earlier test calls wrote for the chosen caller (confirmed): CRM customer → BTC seed, typed number → new caller.
function ResetMemory({ identity, label, disabled }: { identity: Identity | null; label: string; disabled: boolean }) {
  const [open, setOpen] = React.useState(false)
  const [busy, setBusy] = React.useState(false)
  const [done, setDone] = React.useState<string | null>(null)
  async function run() {
    if (!identity) return
    setBusy(true)
    try {
      const r = await resetMemory(identity)
      setDone(r.customer_ids.length ? `Đã reset ${r.customer_ids.join(", ")}: xóa ${r.facts} fact, ${r.calls} cuộc gọi.` : "Số này chưa có memory nào, không cần reset.")
      setOpen(false)
    } catch (e) {
      setDone(errorText(e))
      setOpen(false)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Button type="button" variant="outline" size="sm" className="w-fit" disabled={!identity || disabled} onClick={() => setOpen(true)}>
        <RotateCcw data-icon="inline-start" />
        Reset memory
      </Button>
      {done ? <p className="text-xs text-muted-foreground">{done}</p> : null}
      <Dialog open={open} onOpenChange={(v) => !v && !busy && setOpen(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Reset memory của {label}?</DialogTitle>
            <DialogDescription>
              Xóa hồ sơ và lịch sử cuộc gọi mà các lần test trước đã ghi. Khách CRM quay về dữ liệu seed của BTC, số nhập tay thành khách gọi lần đầu. Không hoàn tác được; transcript ở trang Hội thoại vẫn giữ.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" disabled={busy} onClick={() => setOpen(false)}>
              Hủy
            </Button>
            <Button variant="destructive" disabled={busy} onClick={() => void run()}>
              {busy ? <Spinner data-icon="inline-start" /> : null}
              Reset
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

// Left column: channel, who is calling (CRM customer / new number / typed), call date, LLM and ASR; then "Bắt đầu".
export function SetupPanel({ options, onStart, starting, locked, onAsr }: { options: ConsoleOptions; onStart: (c: StartConfig) => void; starting: boolean; locked: boolean; onAsr: (a: AsrState) => void }) {
  const [channelId, setChannelId] = React.useState(options.channels[0].id)
  const [source, setSource] = React.useState<"crm" | "other">("crm")
  const [crmId, setCrmId] = React.useState("")
  const [typed, setTyped] = React.useState("")
  const [on, setOn] = React.useState(options.default_on)
  const [mode, setMode] = React.useState<StartConfig["mode"]>("chat")
  const [voiceInput, setVoiceInput] = React.useState<VoiceInput>("server")
  const [error, setError] = React.useState<string | null>(null)
  const [view, setView] = React.useState<RuntimeView | null>(null)
  const [models, setModels] = React.useState<LlmModel[]>([])
  const [agentKey, setAgentKey] = React.useState("")
  const [memory, setMemory] = React.useState(true)
  const [rag, setRag] = React.useState(true)
  const [applying, setApplying] = React.useState(false)

  const channel = options.channels.find((c) => c.id === channelId) as Channel
  const eligible = options.crm.filter((c) => c[channel.kind])
  const crm = eligible.find((c) => c.customer_id === crmId)

  React.useEffect(() => {
    void Promise.all([getRuntime(), listModels()])
      .then(([v, m]) => {
        setView(v)
        setModels(m.models)
        setAgentKey(`${v.runtime.roles.agent.provider}/${v.runtime.roles.agent.model}`)
        setMemory(v.runtime.switches.memory_enabled)
        setRag(v.runtime.switches.rag !== "none")
      })
      .catch((e) => setError(errorText(e)))
  }, [])

  const testModels = models.filter((m) => m.kind === "chat" && TEST_PROVIDERS.includes(m.provider))
  const chatItems = Object.fromEntries(testModels.map((m) => [`${m.provider}/${m.model}`, `${m.provider} / ${m.model}${m.enabled ? "" : " (tắt, tự bật)"}`]))
  const current = view ? `${view.runtime.roles.agent.provider}/${view.runtime.roles.agent.model}` : ""
  const dirty = view && (agentKey !== current || memory !== view.runtime.switches.memory_enabled || rag !== (view.runtime.switches.rag !== "none"))

  async function apply() {
    if (!view) return
    const [provider, ...rest] = agentKey.split("/")
    setApplying(true)
    try {
      const picked = testModels.find((m) => m.provider === provider && m.model === rest.join("/"))
      if (picked && !picked.enabled) {
        await patchModel(picked.id, { enabled: true }) // the runtime only accepts enabled catalog models
        setModels((all) => all.map((m) => (m.id === picked.id ? { ...m, enabled: true } : m)))
      }
      const next = await putRuntime({
        ...view.runtime,
        roles: { ...view.runtime.roles, agent: { provider, model: rest.join("/") } },
        switches: { ...view.runtime.switches, memory_enabled: memory, rag: rag ? "sparse_colbert" : "none" },
      })
      setView(next)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setApplying(false)
    }
  }

  async function randomId() {
    try {
      setTyped((await freshIdentity(channel.kind)).value)
      setError(null)
    } catch (e) {
      setError(errorText(e))
    }
  }

  const value = source === "crm" ? (crm?.[channel.kind] ?? "") : typed.trim()
  function start() {
    if (!value) return
    onStart({ identity: { [channel.kind]: value } as Identity, on, channel: channel.id, mode: options.asr ? mode : "chat", voiceInput })
  }

  return (
    <div className="flex flex-col gap-5 p-4">
      <FieldGroup>
        <Field>
          <FieldLabel>Cách test</FieldLabel>
          <div className="grid grid-cols-2 gap-1 rounded-md bg-muted p-1 text-sm">
            {(["chat", "voice"] as const).map((m) => (
              <button key={m} type="button" aria-pressed={mode === m} disabled={locked || (m === "voice" && !options.asr)} onClick={() => setMode(m)} className={`rounded px-2 py-1 disabled:opacity-50 ${mode === m ? "bg-background font-medium shadow-sm" : "text-muted-foreground"}`}>
                {m === "chat" ? "Chat" : "Gọi thoại"}
              </button>
            ))}
          </div>
        </Field>

        {mode === "voice" ? (
          <Field>
            <FieldLabel>Xử lý giọng đầu vào</FieldLabel>
            <div className="grid grid-cols-2 gap-1 rounded-md bg-muted p-1 text-sm">
              {(["server", "browser"] as const).map((v) => (
                <button key={v} type="button" aria-pressed={voiceInput === v} disabled={locked} onClick={() => setVoiceInput(v)} className={`rounded px-2 py-1 disabled:opacity-50 ${voiceInput === v ? "bg-background font-medium shadow-sm" : "text-muted-foreground"}`}>
                  {v === "server" ? "Lớp mới (server)" : "Lớp cũ (trình duyệt)"}
                </button>
              ))}
            </div>
            <FieldDescription>
              {voiceInput === "server"
                ? "Mic gửi liên tục lên gateway; DFN3 + Silero cắt lượt (core/voice/stream). ASR nghe audio gốc."
                : "VAD năng lượng trên trình duyệt (mic.ts) cắt câu, gửi từng file WAV như trước."}
            </FieldDescription>
          </Field>
        ) : null}

        <Field>
          <FieldLabel htmlFor="channel">Kênh vào</FieldLabel>
          <Pick id="channel" value={channelId} items={Object.fromEntries(options.channels.map((c) => [c.id, c.label]))} onChange={(v) => { setChannelId(v); setCrmId("") }} disabled={locked} />
        </Field>

        <Field>
          <FieldLabel>Khách là ai</FieldLabel>
          <div className="grid grid-cols-2 gap-1 rounded-md bg-muted p-1 text-sm">
            {(["crm", "other"] as const).map((s) => (
              <button key={s} type="button" disabled={locked} onClick={() => setSource(s)} className={`rounded px-2 py-1 ${source === s ? "bg-background font-medium shadow-sm" : "text-muted-foreground"}`}>
                {s === "crm" ? "Khách trong CRM" : "Số mới / nhập tay"}
              </button>
            ))}
          </div>
          {source === "crm" ? (
            <>
              <Pick
                id="crm"
                value={crmId}
                items={Object.fromEntries(eligible.map((c) => [c.customer_id, `${c.customer_id} · ${[c.honorific, c.name].filter(Boolean).join(" ")} · ${c.n_orders} đơn`]))}
                onChange={setCrmId}
                disabled={locked}
              />
              {crm ? (
                <p className="text-xs text-muted-foreground">
                  {channel.kind}: <span className="font-mono">{crm[channel.kind]}</span> · miền {crm.region ?? "?"}
                </p>
              ) : (
                <FieldDescription>Chọn một trong {eligible.length} khách có {channel.kind} trong CRM seed của BTC.</FieldDescription>
              )}
            </>
          ) : (
            <>
              <div className="flex gap-2">
                <Input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={channel.kind === "phone" ? "0912345678" : "id"} inputMode={channel.kind === "phone" ? "tel" : "text"} disabled={locked} />
                <Button type="button" variant="outline" onClick={() => void randomId()} disabled={locked} title="Sinh định danh chưa từng gọi">
                  <Dices data-icon="inline-start" />
                  Mới
                </Button>
              </div>
              <FieldDescription>“Mới” sinh số không có trong CRM và chưa từng gọi (số đã gọi sẽ được nhận lại là khách cũ).</FieldDescription>
            </>
          )}
        </Field>

        <ResetMemory key={`${channel.kind}:${value}`} identity={value ? ({ [channel.kind]: value } as Identity) : null} label={source === "crm" && crm ? crm.customer_id : value} disabled={locked} />

        <Field>
          <FieldLabel htmlFor="on">Ngày gọi</FieldLabel>
          <Input id="on" type="date" value={on} onChange={(e) => setOn(e.target.value)} disabled={locked} />
        </Field>
      </FieldGroup>

      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="llm">Model LLM (agent)</FieldLabel>
          <Pick id="llm" value={agentKey} items={chatItems} onChange={setAgentKey} disabled={!view} />
          <div className="flex items-center justify-between gap-2 pt-1 text-sm">
            <label htmlFor="mem" className="text-muted-foreground">Memory dài hạn</label>
            <Switch id="mem" checked={memory} onCheckedChange={setMemory} />
          </div>
          <div className="flex items-center justify-between gap-2 text-sm">
            <label htmlFor="rag" className="text-muted-foreground">RAG chính sách</label>
            <Switch id="rag" checked={rag} onCheckedChange={setRag} />
          </div>
          <FieldDescription>Áp dụng cho mọi cuộc mới của gateway; cuộc đang mở chạy nốt. Đang chạy: <span className="font-mono">{view?.model_label ?? "…"}</span></FieldDescription>
          <Button type="button" variant="outline" size="sm" onClick={() => void apply()} disabled={!dirty || applying}>
            {applying ? <Spinner data-icon="inline-start" /> : <Save data-icon="inline-start" />}
            Áp dụng
          </Button>
        </Field>
        {options.asr ? <AsrBox asr={options.asr} onChange={onAsr} onError={setError} /> : <Badge variant="outline">ASR chưa sẵn sàng</Badge>}
      </FieldGroup>

      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      <Button onClick={start} disabled={!value || starting || locked}>
        {starting ? <Spinner data-icon="inline-start" /> : <Play data-icon="inline-start" />}
        {mode === "voice" ? "Bắt đầu gọi" : "Bắt đầu chat"}
      </Button>
    </div>
  )
}
