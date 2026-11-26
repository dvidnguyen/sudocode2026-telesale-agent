import Link from "next/link"
import { Suspense } from "react"
import { Bell, CircleHelp, MessageSquare, Settings } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import { SidebarTrigger } from "@/components/ui/sidebar"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { CurrentUserMenu } from "@/components/current-user-menu"
import { GlobalSearch } from "@/components/global-search"
import { ThemeToggle } from "@/components/theme-toggle"
import { cn } from "@/lib/utils"

// Red dot on an icon button when there is something unread.
function UnreadDot() {
  return (
    <span
      aria-hidden
      className="absolute top-1 right-1 size-2 rounded-full bg-destructive ring-2 ring-background"
    />
  )
}

function HeaderButton({
  label,
  href,
  unread = false,
  className,
  children,
}: {
  label: string
  href?: string
  unread?: boolean
  className?: string
  children: React.ReactNode
}) {
  const classes = cn("relative", className)
  const button = href ? (
    <Button variant="ghost" size="icon-sm" className={classes} render={<Link href={href} />} nativeButton={false} />
  ) : (
    <Button variant="ghost" size="icon-sm" className={classes} />
  )
  return (
    <Tooltip>
      <TooltipTrigger render={button} aria-label={label}>
        {children}
        {unread && <UnreadDot />}
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

// Top bar of the content area: global search on the left, quick actions on the right.
// Unread flags are placeholders until the gateway exposes them.
export function AppHeader() {
  return (
    // Equal flex sides keep the search centered in the bar.
    <header data-slot="app-header" className="flex h-12 shrink-0 items-center gap-2 border-b bg-background px-3">
      <div className="flex flex-1 items-center">
        {/* On mobile the sidebar is a sheet; this opens it. */}
        <SidebarTrigger className="-ml-1 md:hidden" />
      </div>
      <GlobalSearch />
      <div className="flex flex-1 items-center justify-end gap-0.5">
        <HeaderButton label="Tin nhắn" unread>
          <MessageSquare />
        </HeaderButton>
        <HeaderButton label="Thông báo">
          <Bell />
        </HeaderButton>
        <ThemeToggle />
        <HeaderButton label="Trợ giúp" className="max-sm:hidden">
          <CircleHelp />
        </HeaderButton>
        <HeaderButton label="Cài đặt" href="/settings" className="max-sm:hidden">
          <Settings />
        </HeaderButton>
        <Separator orientation="vertical" className="mx-1.5 h-5 self-center" />
        <Suspense fallback={<Skeleton className="size-7 rounded-full" />}>
          <CurrentUserMenu />
        </Suspense>
      </div>
    </header>
  )
}
