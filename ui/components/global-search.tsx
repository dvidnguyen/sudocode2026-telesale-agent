"use client"

import * as React from "react"
import { Search } from "lucide-react"

import { CommandPalette } from "@/components/command-palette"
import { Kbd } from "@/components/ui/kbd"

// Header search: looks like an input, opens the ⌘K palette (click or ⌘K / Ctrl+K).
export function GlobalSearch() {
  const [open, setOpen] = React.useState(false)

  React.useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        setOpen((o) => !o)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [])

  return (
    <>
      <button
        type="button"
        data-slot="global-search"
        onClick={() => setOpen(true)}
        className="flex h-8 w-full min-w-0 max-w-md items-center gap-2 rounded-lg border border-input bg-background px-2.5 text-sm text-muted-foreground transition-colors outline-none hover:border-foreground/40 focus-visible:border-foreground/80"
        aria-label="Tìm kiếm (⌘K)"
      >
        <Search className="size-4 shrink-0" />
        <span className="flex-1 truncate text-left">Tìm hội thoại, khách hàng, lệnh…</span>
        <Kbd className="max-md:hidden">⌘K</Kbd>
      </button>
      <CommandPalette open={open} onOpenChange={setOpen} />
    </>
  )
}
