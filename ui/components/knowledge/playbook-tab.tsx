"use client"

import { ChevronDown } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import type { ChangelogEntry, Playbook } from "@/lib/types"

// Tab Playbook: the rules in the system prompt, by section, read-only in M1; plus the BTC changelog as parsed.
export function PlaybookTab({ playbook, changelog }: { playbook: Playbook; changelog: ChangelogEntry[] }) {
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Badge>phiên bản {playbook.meta.version}</Badge>
          {playbook.meta.effective ? <Badge variant="outline">hiệu lực {playbook.meta.effective}</Badge> : null}
          <span className="font-mono text-xs text-muted-foreground">{playbook.path.replace(/^.*\/(config\/)/, "$1")}</span>
        </div>
        {playbook.intro ? <p className="text-sm whitespace-pre-wrap text-muted-foreground">{playbook.intro}</p> : null}
        {playbook.sections.map((s) => (
          <Collapsible key={s.heading} defaultOpen className="group/section rounded-lg border">
            <CollapsibleTrigger className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm font-semibold">
              {s.heading}
              <ChevronDown className="size-4 transition-transform group-data-closed/section:-rotate-90" />
            </CollapsibleTrigger>
            <CollapsibleContent>
              <pre className="border-t px-3 py-2 font-sans text-sm whitespace-pre-wrap">{s.text}</pre>
            </CollapsibleContent>
          </Collapsible>
        ))}
        {playbook.meta.handoff_cues ? (
          <div className="rounded-lg border p-3 text-xs">
            <div className="mb-1 font-semibold">handoff_cues (regex chuyển máy, so trên chữ bỏ dấu)</div>
            <code className="break-all text-muted-foreground">{playbook.meta.handoff_cues}</code>
          </div>
        ) : null}
      </div>
      <div className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">Changelog BTC đã parse (versions.py)</h3>
        {changelog.map((c) => (
          <div key={c.chunk_id} className="rounded-lg border p-3 text-sm">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-xs">{c.chunk_id}</span>
              <Badge variant="outline">{c.effective}</Badge>
            </div>
            <div className="mt-1 font-medium">{c.title}</div>
            {c.pairs.length ? (
              <ul className="mt-1 flex flex-col gap-0.5 text-xs text-muted-foreground">
                {c.pairs.map((p, i) => (
                  <li key={i}>
                    {p.field}: {p.old} → <strong className="text-foreground">{p.new}</strong>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ))}
      </div>
    </div>
  )
}
