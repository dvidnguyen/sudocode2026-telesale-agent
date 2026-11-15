"use client"

import * as React from "react"
import { Search } from "lucide-react"

import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Kbd } from "@/components/ui/kbd"

// Global search box in the header. ⌘K / Ctrl+K focuses it. Searching itself (conversations,
// customers, commands) comes with the command palette; for now it is the entry point only.
export function GlobalSearch() {
  const ref = React.useRef<HTMLInputElement>(null)

  React.useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        ref.current?.focus()
        ref.current?.select()
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [])

  return (
    // Header search: focus only darkens the border (no 3px ring), the native search clear button is
    // avoided with type="text".
    <InputGroup className="w-full max-w-md bg-background has-[[data-slot=input-group-control]:focus-visible]:border-ring has-[[data-slot=input-group-control]:focus-visible]:ring-0">
      <InputGroupAddon>
        <Search />
      </InputGroupAddon>
      <InputGroupInput
        ref={ref}
        type="text"
        inputMode="search"
        enterKeyHint="search"
        autoComplete="off"
        placeholder="Tìm hội thoại, khách hàng, lệnh..."
        aria-label="Tìm kiếm"
      />
      <InputGroupAddon align="inline-end" className="max-md:hidden">
        <Kbd>⌘K</Kbd>
      </InputGroupAddon>
    </InputGroup>
  )
}
