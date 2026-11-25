"use client"

import * as React from "react"
import { useRouter } from "next/navigation"
import { CornerDownLeft, MessageSquarePlus, PhoneCall } from "lucide-react"

import { NAV_GROUPS } from "@/components/nav"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandSeparator } from "@/components/ui/command"
import { CommandDialog } from "@/components/ui/command"
import { Kbd } from "@/components/ui/kbd"
import { listCalls } from "@/lib/api"
import { STATUS_LABEL, identityLabel, relativeTime, who } from "@/lib/format"
import type { CallSummary } from "@/lib/types"

// ⌘K palette: pages, actions, recent calls. Opened from the header search box or the shortcut.
export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const router = useRouter()
  const [calls, setCalls] = React.useState<CallSummary[] | null>(null)

  React.useEffect(() => {
    if (!open) return
    let cancelled = false
    listCalls()
      .then((list) => {
        if (!cancelled) setCalls(list.slice(0, 8))
      })
      .catch(() => {
        if (!cancelled) setCalls([])
      })
    return () => {
      cancelled = true
    }
  }, [open])

  function go(href: string) {
    onOpenChange(false)
    router.push(href)
  }

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} title="Tìm kiếm" description="Trang, hành động, hội thoại gần đây" className="top-[12svh] sm:max-w-xl">
      <Command>
        <CommandInput placeholder="Tìm trang, lệnh hay hành động…" />
        <CommandList className="max-h-[min(26rem,calc(76svh-6rem))]">
          <CommandEmpty>Không có kết quả.</CommandEmpty>
          <CommandGroup heading="Hành động">
            <CommandItem value="cuộc gọi mới khách gọi nhắn" onSelect={() => go("/conversations?new=1")}>
              <MessageSquarePlus />
              Cuộc gọi mới
            </CommandItem>
          </CommandGroup>
          <CommandSeparator />
          <CommandGroup heading="Điều hướng">
            {NAV_GROUPS.flatMap((g) => g.items).map((item) => (
              <CommandItem key={item.href} value={`${item.title} ${item.href}`} onSelect={() => go(item.href)}>
                <item.icon />
                {item.title}
              </CommandItem>
            ))}
          </CommandGroup>
          {calls?.length ? (
            <>
              <CommandSeparator />
              <CommandGroup heading="Hội thoại gần đây">
                {calls.map((c) => (
                  <CommandItem key={c.session_id} value={`${who(c.customer)} ${identityLabel(c.identity)} ${c.session_id}`} onSelect={() => go(`/conversations?session=${encodeURIComponent(c.session_id)}`)}>
                    <PhoneCall />
                    <span className="truncate">{who(c.customer)}</span>
                    <span className="truncate text-muted-foreground">
                      {identityLabel(c.identity)} · {c.ended ? STATUS_LABEL.ended : STATUS_LABEL.open} · {relativeTime(c.updated_at)}
                    </span>
                  </CommandItem>
                ))}
              </CommandGroup>
            </>
          ) : null}
        </CommandList>
        <div className="flex items-center gap-3 border-t px-3 py-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-1">
            <Kbd>↑</Kbd>
            <Kbd>↓</Kbd> di chuyển
          </span>
          <span className="flex items-center gap-1">
            <Kbd>
              <CornerDownLeft className="size-3" />
            </Kbd>
            chọn
          </span>
          <span className="ml-auto flex items-center gap-1">
            <Kbd>esc</Kbd> đóng
          </span>
        </div>
      </Command>
    </CommandDialog>
  )
}
