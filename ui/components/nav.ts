import {
  Activity,
  BookOpen,
  CalendarClock,
  Cpu,
  LayoutDashboard,
  Lightbulb,
  MessageSquareText,
  PhoneCall,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react"

export type NavItem = { title: string; href: string; icon: LucideIcon }
export type NavGroup = { id: string; title: string; items: NavItem[] }

// Sidebar structure (spec in CLAUDE.md). Items are routes under app/(app)/.
export const NAV_GROUPS: NavGroup[] = [
  {
    id: "operations",
    title: "Vận hành",
    items: [
      { title: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
      { title: "Hội thoại", href: "/conversations", icon: MessageSquareText },
      { title: "Khách hàng", href: "/customers", icon: Users },
      { title: "Lịch gọi lại", href: "/callbacks", icon: CalendarClock },
      { title: "Gọi thử (voice)", href: "/call", icon: PhoneCall },
    ],
  },
  {
    id: "agent",
    title: "Agent",
    items: [
      { title: "Trace", href: "/trace", icon: Activity },
      { title: "Tri thức", href: "/knowledge", icon: BookOpen },
      { title: "Models", href: "/models", icon: Cpu },
      { title: "Lỗ hổng kiến thức", href: "/knowledge-gaps", icon: Lightbulb },
    ],
  },
  {
    id: "system",
    title: "Hệ thống",
    items: [{ title: "Cài đặt", href: "/settings", icon: Settings }],
  },
]

export const NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items)
