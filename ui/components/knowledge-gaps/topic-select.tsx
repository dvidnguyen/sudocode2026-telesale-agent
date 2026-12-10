"use client"

import * as React from "react"

import { UNCLASSIFIED_TOPIC_LABEL } from "@/components/knowledge-gaps/queue-model"
import { Field, FieldLabel } from "@/components/ui/field"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { listC5Topics } from "@/lib/api"
import type { C5TopicDefinition } from "@/lib/types"

export function TopicSelect({ value, onChange }: {
  value: string | null
  onChange: (topic: string | null) => void
}) {
  const [topics, setTopics] = React.useState<C5TopicDefinition[]>([])
  const id = React.useId()

  React.useEffect(() => {
    let cancelled = false
    listC5Topics().then(
      (items) => { if (!cancelled) setTopics(items) },
      () => {},
    )
    return () => { cancelled = true }
  }, [])

  const items = { unclassified: UNCLASSIFIED_TOPIC_LABEL, ...Object.fromEntries(topics.map(({ id, label }) => [id, label])) }
  return (
    <Field>
      <FieldLabel htmlFor={id}>Chủ đề C.5</FieldLabel>
      <Select items={items} value={value ?? "unclassified"} onValueChange={(topic) => onChange(topic === "unclassified" ? null : topic)}>
        <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent>
          {Object.entries(items).map(([key, label]) => <SelectItem key={key} value={key}>{label}</SelectItem>)}
        </SelectContent>
      </Select>
    </Field>
  )
}
