"use client"

import * as React from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { ChevronDown, Headset, PanelLeftClose, PanelLeftOpen } from "lucide-react"

import { GlidePane } from "@/components/glass/glide-pane"
import { Button } from "@/components/ui/button"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { NAV_GROUPS } from "@/components/nav"

const APP_NAME = "Telesale Agent"

// Stagger between rows: 33ms, scaled by sqrt(10 / rows) past 10 rows so a long list does not wait.
function rowGap(rows: number) {
  return rows > 10 ? Math.round(33 * Math.sqrt(10 / rows)) : 33
}

// Collapse / expand button (top right of the sidebar header). Keyboard: ⌘B / Ctrl+B (SidebarProvider).
function SidebarToggle() {
  const { state, toggleSidebar } = useSidebar()
  const collapsed = state === "collapsed"
  const label = collapsed ? "Mở sidebar" : "Thu gọn sidebar"
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <Button variant="ghost" size="icon-sm" onClick={toggleSidebar} aria-label={label} />
        }
      >
        {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
      </TooltipTrigger>
      <TooltipContent side="right">{label} (⌘B)</TooltipContent>
    </Tooltip>
  )
}

export function AppSidebar() {
  const pathname = usePathname()
  const { state } = useSidebar()
  const iconMode = state === "collapsed"
  // Which groups the user folded. In icon mode every group stays open: the labels are hidden, so a
  // folded group could not be reopened and its items would vanish from the rail.
  const [folded, setFolded] = React.useState<Record<string, boolean>>({})

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <div className="flex h-8 items-center gap-2 group-data-[collapsible=icon]:justify-center">
          <div className="flex items-center gap-2 overflow-hidden group-data-[collapsible=icon]:hidden">
            <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground">
              <Headset className="size-4" />
            </div>
            <span className="truncate text-sm font-semibold">{APP_NAME}</span>
          </div>
          <div className="ml-auto group-data-[collapsible=icon]:ml-0">
            <SidebarToggle />
          </div>
        </div>
      </SidebarHeader>

      <SidebarContent className="relative isolate">
        <GlidePane selector='[data-slot="sidebar-menu-button"][data-active]' />
        {NAV_GROUPS.map((group) => (
          <Collapsible
            key={group.id}
            open={iconMode || !folded[group.id]}
            onOpenChange={(open) => setFolded((f) => ({ ...f, [group.id]: !open }))}
            className="group/collapsible"
          >
            <SidebarGroup>
              <SidebarGroupLabel render={<CollapsibleTrigger />}>
                {group.title}
                <ChevronDown className="ml-auto transition-transform duration-200 group-data-closed/collapsible:-rotate-90" />
              </SidebarGroupLabel>
              <CollapsibleContent>
                {/* Guide line under the label, along the items; gone in icon mode. */}
                <SidebarGroupContent className="ml-2.5 w-auto border-l border-sidebar-border pl-2 group-data-[collapsible=icon]:ml-0 group-data-[collapsible=icon]:border-l-0 group-data-[collapsible=icon]:pl-0">
                  <SidebarMenu>
                    {group.items.map((item, row) => {
                      const active = pathname === item.href || pathname.startsWith(`${item.href}/`)
                      return (
                        <SidebarMenuItem
                          key={item.href}
                          // Rows mount when the group opens and stagger in 33ms apart (closer past 10 rows).
                          // Closing animates the panel only, so every row leaves at once.
                          className="animate-sidebar-row-in [animation-delay:calc(var(--row)*var(--row-gap))] motion-reduce:animate-none"
                          style={{ "--row": row, "--row-gap": `${rowGap(group.items.length)}ms` } as React.CSSProperties}
                        >
                          <SidebarMenuButton
                            render={<Link href={item.href} />}
                            isActive={active}
                            tooltip={item.title}
                          >
                            <item.icon />
                            <span>{item.title}</span>
                          </SidebarMenuButton>
                        </SidebarMenuItem>
                      )
                    })}
                  </SidebarMenu>
                </SidebarGroupContent>
              </CollapsibleContent>
            </SidebarGroup>
          </Collapsible>
        ))}
      </SidebarContent>
      <SidebarRail />
    </Sidebar>
  )
}
