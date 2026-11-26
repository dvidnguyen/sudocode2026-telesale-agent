"use client"

import { Moon, Sun } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { THEME_KEY } from "@/lib/theme"

// Light / dark switch. The class on <html> is the state (set before paint by the script in app/layout.tsx).
export function ThemeToggle() {
  function toggle() {
    const dark = document.documentElement.classList.toggle("dark")
    try {
      localStorage.setItem(THEME_KEY, dark ? "dark" : "light")
    } catch {
      // private window: the choice lasts until reload
    }
  }
  return (
    <Tooltip>
      <TooltipTrigger render={<Button variant="ghost" size="icon-sm" onClick={toggle} />} aria-label="Đổi sáng / tối">
        <Moon className="dark:hidden" />
        <Sun className="hidden dark:block" />
      </TooltipTrigger>
      <TooltipContent>Đổi sáng / tối</TooltipContent>
    </Tooltip>
  )
}
