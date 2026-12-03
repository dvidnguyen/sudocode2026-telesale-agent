import { Check, ClipboardCheck, Database, FileText, LoaderCircle, type LucideIcon } from "lucide-react"

import { cn } from "@/lib/utils"
import type { C5KnowledgeIndexState } from "@/lib/types"

export const INDEX_STATUS: Record<C5KnowledgeIndexState, string> = {
  indexed: "Đã nạp vào RAG",
  missing: "Chưa có trong RAG",
  outdated: "RAG còn bản cũ",
  unknown: "Chưa xác nhận trạng thái RAG",
}

function IngestStep({ icon: Icon, label, done, active }: {
  icon: LucideIcon
  label: string
  done?: boolean
  active?: boolean
}) {
  return (
    <li className={cn("relative flex min-w-0 flex-1 flex-col items-center gap-1 text-center text-xs",
      "not-last:after:absolute not-last:after:top-4 not-last:after:left-[calc(50%+1.25rem)] not-last:after:w-[calc(100%-2.5rem)] not-last:after:border-t not-last:after:border-border",
      active ? "text-primary" : "text-muted-foreground")}>
      <span className={cn("relative z-10 grid size-8 place-items-center rounded-full border",
        done && "border-success/30 bg-success/10 text-success",
        active && "border-primary/50 bg-primary/10")}>
        {done ? <Check className="size-4" aria-hidden="true" />
          : active ? <LoaderCircle className="size-4 motion-safe:animate-spin" aria-hidden="true" />
          : <Icon className="size-4" aria-hidden="true" />}
      </span>
      <span>{label}</span>
    </li>
  )
}

export function KnowledgeIngestProgress({ stored, publishing, indexState }: {
  stored: boolean
  publishing: boolean
  indexState?: C5KnowledgeIndexState
}) {
  const indexed = indexState === "indexed"
  const status = indexed ? INDEX_STATUS.indexed
    : publishing ? stored ? "Đang đồng bộ với RAG…" : "Đang đưa tài liệu vào kho…"
      : stored ? INDEX_STATUS[indexState ?? "unknown"] : "Đã duyệt · Chờ đưa vào kho"

  return (
    <div className="min-w-0 space-y-2 rounded-lg border bg-muted/20 p-3">
      <ol aria-label="Các bước đưa tài liệu vào kho" className="flex items-start justify-between">
        <IngestStep icon={ClipboardCheck} label="Duyệt" done />
        <IngestStep icon={FileText} label="Lưu tài liệu" done={stored} active={publishing && !stored} />
        <IngestStep icon={Database} label="Nạp vào RAG" done={indexed} active={publishing && stored && !indexed} />
      </ol>
      <p role="status" className={cn("text-center text-xs font-medium", indexed ? "text-success" : "text-muted-foreground")}>{status}</p>
    </div>
  )
}
