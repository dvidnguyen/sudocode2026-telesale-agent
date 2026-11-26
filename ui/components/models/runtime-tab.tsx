"use client"

import * as React from "react"
import { Save } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { ApiError, putRuntime } from "@/lib/api"
import { JUDGE_MODE_LABEL, ROLE_LABEL } from "@/lib/format"
import type { JudgeMode, LlmModel, RuntimeDoc, RuntimeView } from "@/lib/types"

const CHAT_ROLES = ["agent", "decider", "observer", "extractor"] as const
const MODES: JudgeMode[] = ["off", "shadow", "on"]

function RoleSelect({ id, value, options, onChange }: { id: string; value: string; options: Record<string, string>; onChange: (v: string) => void }) {
  return (
    <Select items={options} value={value} onValueChange={(v) => v && onChange(v)}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {Object.keys(options).map((k) => (
            <SelectItem key={k} value={k}>
              {options[k]}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}

// Tab Runtime: which enabled model each role uses, the judge modes; applies to new calls only.
export function RuntimeTab({ view, models, onApplied, onError }: { view: RuntimeView; models: LlmModel[]; onApplied: (v: RuntimeView) => void; onError: (msg: string) => void }) {
  // The draft starts from the server view; the parent remounts this tab (key) whenever a new view is applied.
  const [doc, setDoc] = React.useState<RuntimeDoc>(view.runtime)
  const [saving, setSaving] = React.useState(false)
  const chatOptions = Object.fromEntries(models.filter((m) => m.enabled && m.kind === "chat").map((m) => [`${m.provider}/${m.model}`, `${m.provider} / ${m.model}`]))
  const judgeOptions = Object.fromEntries(models.filter((m) => m.enabled && m.kind === "judge").map((m) => [m.model, `${m.provider} / ${m.model}`]))
  const dirty = JSON.stringify(doc) !== JSON.stringify(view.runtime)

  function setRole(role: (typeof CHAT_ROLES)[number], key: string) {
    const [provider, ...rest] = key.split("/")
    setDoc((d) => ({ ...d, roles: { ...d.roles, [role]: { provider, model: rest.join("/") } } }))
  }

  async function apply() {
    setSaving(true)
    try {
      onApplied(await putRuntime(doc))
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Không áp dụng được.")
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="pane flex max-w-2xl flex-col gap-4 p-5">
      <p className="text-sm text-muted-foreground">
        Đang chạy: <span className="font-mono text-foreground">{view.model_label}</span>
        {view.applied_at ? ` · áp dụng ${view.applied_at.slice(11, 16)}` : ""} · nguồn {view.source === "db" ? `đã lưu${view.updated_by ? ` bởi ${view.updated_by}` : ""}` : ".env"}.
        Đổi vai áp cho <strong>cuộc mới</strong>; cuộc đang mở chạy nốt. Runner eval vẫn đọc .env.
      </p>
      <FieldGroup>
        {CHAT_ROLES.map((role) => (
          <Field key={role}>
            <FieldLabel htmlFor={`role-${role}`}>{ROLE_LABEL[role]}</FieldLabel>
            <RoleSelect id={`role-${role}`} value={`${doc.roles[role].provider}/${doc.roles[role].model}`} options={chatOptions} onChange={(v) => setRole(role, v)} />
          </Field>
        ))}
        <Field>
          <FieldLabel htmlFor="role-judge">{ROLE_LABEL.judge}</FieldLabel>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <RoleSelect id="role-judge" value={doc.roles.judge.model} options={judgeOptions} onChange={(v) => setDoc((d) => ({ ...d, roles: { ...d.roles, judge: { ...d.roles.judge, model: v } } }))} />
            <RoleSelect id="judge-verify" value={doc.roles.judge.verify} options={Object.fromEntries(MODES.map((m) => [m, `Verify: ${JUDGE_MODE_LABEL[m]}`]))} onChange={(v) => setDoc((d) => ({ ...d, roles: { ...d.roles, judge: { ...d.roles.judge, verify: v as JudgeMode } } }))} />
            <RoleSelect id="judge-approve" value={doc.roles.judge.approve} options={Object.fromEntries(MODES.map((m) => [m, `Approve: ${JUDGE_MODE_LABEL[m]}`]))} onChange={(v) => setDoc((d) => ({ ...d, roles: { ...d.roles, judge: { ...d.roles.judge, approve: v as JudgeMode } } }))} />
          </div>
          <FieldDescription>Verify chấm câu trả lời sau khi gửi (on = cờ cho QA). Approve duyệt tool khó hoàn tác trước khi chạy (on = chặn handoff thừa).</FieldDescription>
        </Field>
      </FieldGroup>
      <div>
        <Button onClick={() => void apply()} disabled={!dirty || saving}>
          {saving ? <Spinner data-icon="inline-start" /> : <Save data-icon="inline-start" />}
          Áp dụng cho cuộc mới
        </Button>
      </div>
    </div>
  )
}
