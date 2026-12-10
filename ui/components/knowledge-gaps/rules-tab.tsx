"use client"

import * as React from "react"
import { UNCLASSIFIED_TOPIC_LABEL } from "@/components/knowledge-gaps/queue-model"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { saveC5Rules, trialC5Rules } from "@/lib/api"
import type { C5Rules, C5RulesDraft, C5RulesTrial } from "@/lib/types"

const BASIS = { btc: "BTC", btc_inferred: "Diễn giải từ BTC", team: "Nhóm quy định" } as const

function RuleField({ label, value, onChange, multiline = false, maxLength }: {
  label: string
  value: string
  onChange?: (value: string) => void
  multiline?: boolean
  maxLength?: number
}) {
  if (!onChange) {
    return (
      <div>
        <h3 className="mb-1 text-xs font-medium text-muted-foreground">{label}</h3>
        <p className="text-sm whitespace-pre-line wrap-break-word">{value}</p>
      </div>
    )
  }
  return (
    <label className="flex min-w-0 flex-col gap-1.5 text-sm font-medium">
      {label}
      {multiline ? (
        <Textarea className="min-h-24 font-normal" value={value} onChange={(event) => onChange(event.target.value)} maxLength={maxLength} />
      ) : (
        <Input className="font-normal" value={value} onChange={(event) => onChange(event.target.value)} maxLength={maxLength} />
      )}
    </label>
  )
}

export function RulesTab({ rules, onSaved }: { rules: C5Rules; onSaved: (rules: C5Rules) => void }) {
  const [selection, setSelection] = React.useState("product")
  const [draft, setDraft] = React.useState<C5RulesDraft | null>(null)
  const [guidance, setGuidance] = React.useState<string | null>(null)
  const [question, setQuestion] = React.useState("")
  const [answer, setAnswer] = React.useState("")
  const [trial, setTrial] = React.useState<(C5RulesTrial & { isDraft: boolean }) | null>(null)
  const [busy, setBusy] = React.useState<"save" | "trial" | null>(null)
  const [error, setError] = React.useState("")
  const [trialError, setTrialError] = React.useState("")
  const [notice, setNotice] = React.useState("")
  const trialPanel = React.useRef<HTMLDetailsElement>(null)
  const trialQuestion = React.useRef<HTMLTextAreaElement>(null)
  const detailsId = React.useId()
  const editing = Boolean(draft) && rules.can_edit
  const cases = rules.cases.map((rule) => ({ ...rule, ...draft?.cases.find(({ id }) => id === rule.id) }))
  const topics = rules.topics.map((topic) => ({ ...topic, ...draft?.topics.find(({ id }) => id === topic.id) }))
  const options = topics.map(({ id, label }) => ({ id, label }))
  const selected = options.find(({ id }) => id === selection)?.id ?? options[0]?.id
  const chosenTopic = topics.find(({ id }) => id === selected)
  const currentGuidance = rules.topic_guidance.join("\n")
  const normalizedGuidance = guidance?.split("\n").map((line) => line.trim()).filter(Boolean)
  const changedGuidance = normalizedGuidance && normalizedGuidance.join("\n") !== currentGuidance ? normalizedGuidance : undefined
  const changed = (draft?.cases.length ?? 0) + (draft?.topics.length ?? 0) + Number(changedGuidance !== undefined)
  const stale = draft !== null && rules.version !== draft.base_version

  function changeCase(rule: C5RulesDraft["cases"][number]) {
    setDraft((prev) => prev && ({ ...prev, cases: [...prev.cases.filter(({ id }) => id !== rule.id), rule] }))
    setTrial(null)
  }

  function changeTopic(topic: C5RulesDraft["topics"][number]) {
    setDraft((prev) => prev && ({ ...prev, topics: [...prev.topics.filter((item) => item.id !== topic.id), topic] }))
    setTrial(null)
  }

  function clearDraft() {
    setDraft(null)
    setGuidance(null)
    setError("")
    setTrialError("")
    setTrial(null)
  }

  function requestDraft() {
    if (!draft || !changed) return undefined
    const lines = [...draft.cases.flatMap(({ title, example, guidance }) => [title, example, guidance]),
      ...draft.topics.flatMap(({ label, guidance, raise_guidance, skip_guidance, example }) => [label, guidance, raise_guidance ?? "", skip_guidance ?? "", example ?? ""]), ...(changedGuidance ?? [])]
    if (lines.some((line) => !line.trim()) || changedGuidance?.length === 0) {
      throw new Error("Hãy điền nội dung cho các trường đã sửa.")
    }
    if (changedGuidance && (changedGuidance.length > 12 || changedGuidance.some((line) => line.length > 2000))) {
      throw new Error("Quy tắc phân nhóm cho phép tối đa 12 dòng, mỗi dòng tối đa 2.000 ký tự.")
    }
    return { ...draft, topic_guidance: changedGuidance }
  }

  async function save() {
    if (busy || stale) return
    setError("")
    setNotice("")
    try {
      const edits = requestDraft()
      if (!edits) return
      setBusy("save")
      const saved = await saveC5Rules(edits)
      clearDraft()
      onSaved(saved)
      setNotice(`Đã lưu v${saved.version}.`)
    } catch (error) {
      setError(error instanceof Error ? error.message : "Không lưu được bộ luật.")
    } finally {
      setBusy(null)
    }
  }

  async function test(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || stale || !question.trim()) return
    setTrialError("")
    setTrial(null)
    try {
      const edits = requestDraft()
      setBusy("trial")
      const result = await trialC5Rules({ question: question.trim(), answer: answer.trim(), draft: edits })
      setTrial({ ...result, isDraft: Boolean(edits) })
    } catch (error) {
      setTrialError(error instanceof Error ? error.message : "Không chạy được ca thử.")
    } finally {
      setBusy(null)
    }
  }

  function selectRule(id: string) {
    setSelection(id)
  }

  function fillTrialFromExample(example: string) {
    setQuestion(example)
    setAnswer("")
    setTrial(null)
    setTrialError("")
    if (trialPanel.current) trialPanel.current.open = true
    trialQuestion.current?.focus()
  }

  return (
    <div className="grid min-w-0 gap-3">
      <div className="pane min-w-0 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2.5 sm:px-4">
          <p className="text-sm font-medium">Quy tắc theo chủ đề</p>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs tabular-nums text-muted-foreground">v{rules.version}</span>
            {!rules.enabled ? <span className="text-xs text-muted-foreground">Đang tắt xét tự động</span> : null}
            {rules.can_edit && (editing ? (
              <>
                <Button type="button" variant="ghost" size="sm" disabled={!!busy} onClick={clearDraft}>Hủy</Button>
                <Button type="button" size="sm" disabled={!!busy || !changed || stale} onClick={save}>
                  {busy === "save" ? "Đang lưu…" : "Lưu"}
                </Button>
              </>
            ) : (
              <Button type="button" variant="outline" size="sm" disabled={!!busy} onClick={() => {
                setDraft({ base_version: rules.version, cases: [], topics: [] })
                setNotice("")
                setError("")
              }}>Chỉnh sửa</Button>
            ))}
          </div>
        </div>
        {stale || error || notice ? (
          <div className="border-b px-4 py-2 text-sm">
            {stale ? <p role="alert" className="text-destructive">Có phiên bản mới. Hãy hủy và mở lại bản nháp.</p> : null}
            {error ? <p role="alert" className="text-destructive">{error}</p> : null}
            {notice ? <p role="status" className="text-success">{notice}</p> : null}
          </div>
        ) : null}
        <div className="grid min-w-0 md:grid-cols-[minmax(13rem,1fr)_minmax(0,2fr)]">
          <div className="min-w-0 border-b p-3 md:hidden">
            <Select items={Object.fromEntries(options.map(({ id, label }) => [id, label]))}
              value={selected} onValueChange={(id) => id && selectRule(id)}>
              <SelectTrigger className="w-full min-w-0" aria-label="Chọn chủ đề">
                <SelectValue className="truncate" />
              </SelectTrigger>
              <SelectContent>
                {options.map(({ id, label }) => <SelectItem key={id} value={id}>{label}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <nav aria-label="Chủ đề ghi nhận" className="hidden max-h-80 space-y-1 overflow-y-auto border-r p-2 md:block">
            {options.map(({ id, label }) => (
              <Button key={id} type="button" variant={id === selected ? "secondary" : "ghost"}
                size="sm" aria-current={id === selected ? "true" : undefined}
                className="h-auto min-h-8 w-full justify-start py-1.5 text-left whitespace-normal"
                onClick={() => selectRule(id)}>
                {label}
              </Button>
            ))}
          </nav>
          <fieldset aria-label="Quy tắc của chủ đề" disabled={!!busy} className="grid min-w-0 content-start gap-3 p-4 sm:p-5">
            {chosenTopic ? <>
              {editing ? <RuleField label="Tên chủ đề" value={chosenTopic.label} maxLength={180}
                onChange={(label) => changeTopic({ ...chosenTopic, label })} />
                : <h2 className="text-base font-semibold">{chosenTopic.label}</h2>}
              <RuleField label="Phạm vi" value={chosenTopic.guidance} multiline maxLength={2000}
                onChange={editing ? (guidance) => changeTopic({ ...chosenTopic, guidance }) : undefined} />
              <div className="grid gap-4 border-t pt-4 lg:grid-cols-2">
                <RuleField label="Khi nào ghi nhận?" value={chosenTopic.raise_guidance ?? ""} multiline maxLength={2000}
                  onChange={editing ? (raise_guidance) => changeTopic({ ...chosenTopic, raise_guidance }) : undefined} />
                <RuleField label="Khi nào bỏ qua?" value={chosenTopic.skip_guidance ?? ""} multiline maxLength={2000}
                  onChange={editing ? (skip_guidance) => changeTopic({ ...chosenTopic, skip_guidance }) : undefined} />
              </div>
              <div className="flex flex-wrap items-end justify-between gap-2 rounded-lg bg-muted/35 p-3">
                <div className="min-w-0 flex-1"><RuleField label="Ví dụ" value={chosenTopic.example ?? ""} maxLength={500}
                  onChange={editing ? (example) => changeTopic({ ...chosenTopic, example }) : undefined} /></div>
                {rules.can_edit && <Button type="button" variant="outline" size="sm"
                  onClick={() => fillTrialFromExample(chosenTopic.example ?? "")}>Thử ví dụ</Button>}
              </div>
            </> : null}

          </fieldset>
        </div>
      </div>

      {rules.can_edit ? (
        <details ref={trialPanel} className="pane px-4 py-3">
          <summary className="w-fit cursor-pointer text-sm font-medium">Thử quy tắc</summary>
          <form className="mt-3 grid min-w-0 gap-3" onSubmit={test}>
            <fieldset disabled={!!busy} className="grid gap-2">
              <label className="grid gap-1.5 text-sm font-medium">
                Câu hỏi mẫu
                <Textarea ref={trialQuestion} required maxLength={500} value={question} onChange={(event) => {
                  setQuestion(event.target.value)
                  setTrial(null)
                  setTrialError("")
                }} placeholder="Shop có gói quà không?" />
              </label>
              <details className="text-xs text-muted-foreground">
                <summary className="w-fit cursor-pointer">Thêm câu trả lời của trợ lý</summary>
                <Textarea className="mt-2" aria-label="Câu trả lời của trợ lý" maxLength={1000} value={answer}
                  onChange={(event) => { setAnswer(event.target.value); setTrial(null); setTrialError("") }} />
              </details>
            </fieldset>
            <Button type="submit" size="sm" className="justify-self-start" disabled={!!busy || !question.trim() || stale}
              aria-controls={detailsId}>
              {busy === "trial" ? "Đang xét…" : changed ? "Thử bản nháp" : "Thử câu hỏi"}
            </Button>
            <div id={detailsId} hidden={!trialError && !trial}>
              {trialError ? <p role="alert" className="text-sm text-destructive">{trialError}</p> : null}
              {trial ? (
                <div role="status" className="grid gap-2 rounded-lg border bg-muted/30 p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={trial.raise ? "default" : "secondary"}>{trial.raise ? "Ghi nhận" : "Bỏ qua"}</Badge>
                    {trial.raise ? <span>{topics.find(({ id }) => id === trial.topic)?.label ?? UNCLASSIFIED_TOPIC_LABEL}</span> : null}
                    {trial.isDraft ? <span className="text-xs text-muted-foreground">Bản nháp</span> : null}
                  </div>
                  <p>{trial.reason}</p>
                  {trial.rule_id || trial.missing || trial.source_ref ? (
                    <details className="text-xs text-muted-foreground">
                      <summary className="w-fit cursor-pointer">Chi tiết kết quả</summary>
                      {trial.rule_id ? <p className="mt-1">{trial.rule_id} · {trial.rule_title}</p> : null}
                      {trial.missing ? <p>Thiếu dữ kiện · {trial.missing}</p> : null}
                      {trial.source_ref ? <p>Nguồn · {trial.source_ref}</p> : null}
                    </details>
                  ) : null}
                </div>
              ) : null}
            </div>
          </form>
        </details>
      ) : null}

      <details className="px-4 py-1 text-muted-foreground">
        <summary className="w-fit cursor-pointer text-xs">Điều kiện chung</summary>
        <p className="mt-3 text-sm">{rules.goal}</p>
        <p className="mt-3 text-sm">Chỉ ghi nhận câu hỏi cụ thể còn thiếu căn cứ. “Tài liệu gốc ghi chưa có thông tin” áp dụng cho mọi chủ đề, không tạo thành một nhóm hàng đợi riêng.</p>
        <div className="my-4"><RuleField label="Cách chia chủ đề (mỗi dòng một quy tắc)" value={guidance ?? currentGuidance} multiline
          onChange={editing ? (value) => { setGuidance(value); setTrial(null) } : undefined} /></div>
        <div className="space-y-2">{cases.map((rule) => <details key={rule.id} className="rounded-lg border p-3 text-sm">
          <summary className="cursor-pointer">{rule.action === "raise" ? "Ghi nhận" : "Bỏ qua"} · {rule.title}</summary>
          <div className="mt-3 space-y-3"><RuleField label="Hướng dẫn dùng chung" value={rule.guidance} multiline maxLength={2000}
            onChange={editing ? (guidance) => changeCase({ id: rule.id, title: rule.title, example: rule.example, guidance }) : undefined} />
            <p className="text-xs">{rule.id} · {BASIS[rule.basis_type]} · {rule.basis}</p></div>
        </details>)}</div>

        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
          {rules.conditions.map(({ id, title }) => <li key={id}>{title}</li>)}
          {rules.safety.map((text) => <li key={text}>{text}</li>)}
          {rules.code_rules.map(({ id, title, when }) => <li key={id}><span className="text-muted-foreground">{when} · </span>{title}</li>)}
        </ul>
      </details>
    </div>
  )
}
